# Nikon Z6 II research notes

**Stage 49 · [Menu/REC → guest NLC8](experiments/nikon-movie49.md).**
[Unmodified preview and native list cadence](experiments/nikon-fx49.md)
→ [SIDE allocation generations](experiments/nikon-side49.md) and
[W8 word publication](experiments/nikon-w849.md)
→ [two-session negative](experiments/nikon-lifecycle49.md)
→ [value queues, returned waits and measured copies](experiments/nikon-movie49.md#movie49-results)
→ [100-image first REC](experiments/nikon-movie49.md#movie49-long)
and [ARM payload comparison](experiments/nikon-movie49.md#movie49-ab).
Do not conflate file continuity, historical phase, register age and memory reads.

**Stage 48 · [Nikon NEF jobs → NLC8 on FAT](experiments/nikon-nef48.md).**
[Original descriptor, driver and completion](experiments/nikon-nef48-service.md)
→ [actual plane reads, callback controls and guest publication](experiments/nikon-nef48.md#nef48-control).
[Historical SIDE assignment epochs](experiments/nikon-nef48-side.md)
are not backing leases. [Fresh object probes](experiments/nikon-nef48.md#nef48-life)
show the same object address programmed for smaller geometry before
dequeue. Keep short-file integrity distinct from sustained recording.

**Stage 47 · Preview recording is independent of the movie.**
[Slot assignment and pending records](experiments/nikon-route47-producer.md)
→ [actual selection and Q18 rejection](experiments/nikon-route47.md).
[W2 construction and reuse](experiments/nikon-route47-side.md) are
distinct from [wide preview and direct FAT files](experiments/nikon-route47-direct.md).
A fresh diagnostic FE source need not have an owned physical W8.

**Stage 46 · [W1 → live AVC → FAT](experiments/nikon-avc46.md).**
[Original store sites and full refill to shutdown](experiments/nikon-avc46.md#avc46-stores),
[paired first recordings](experiments/nikon-avc46.md#avc46-pair),
[card allocation vs workspace](experiments/nikon-avc46-layout.md),
[active pre-START byte reads](experiments/nikon-avc46.md#avc46-carry),
[what metadata and decode establish](experiments/nikon-avc46-tags.md)
and [why a separate NLC route is not an AVC result](nikon/native-comparison.md#stage-46--width-is-not-precision).
Keep the stock FHD driver contract as the control; distinguish compatible
command roles from identical physical addresses or valid pixel ownership.

**Stage 45 · [Movie menu → live session → original guest movies](experiments/nikon-menu45.md).**
[Stock control vs independent RAM option](experiments/nikon-menu45.md#menu45-command),
[full color across new registrations](experiments/nikon-menu45.md#menu45-profile),
[actual inputs, old writers and file verification](experiments/nikon-menu45.md#menu45-files).
The second REC keeps On without another choice. Off restores all
measured color jobs, not proof of clean pixels at every presentation.
Use the active choice, not a boot-window copy or a menu screenshot
alone. Hardware remains untested.

**Stage 44 · [mode-10 ownership](experiments/nikon-ownership44.md).**
[Independent enqueue order](experiments/nikon-ownership44.md#ownership44-order),
[44/52 vs 0/152 and the eight exceptions](experiments/nikon-ownership44.md#ownership44-archive),
[unchanged guest vs switch](experiments/nikon-ownership44.md#ownership44-stock),
[passive release/copy probe and original guest files](experiments/nikon-ownership44.md#ownership44-live).
Mixed inputs and reversals do not require the color change.
Late STOP yields 50 / 49 distinct verified visible N-Log sources,
not continuous output. Distinguish a repeated limitation of this
stand from a finding about physical Nikon hardware.

**Stage 43 · [guest-side mode-10 switch](experiments/nikon-session.md).**
[Original inputs and consumers](experiments/nikon-session-origin.md),
[changed branch vs the K sham](experiments/nikon-session.md#session-branch),
[three N-Log sources in one M1 file](experiments/nikon-session.md#session-card),
[second-clip state vs buffer carry](experiments/nikon-session.md#session-return)
and [movement vs continuity](experiments/nikon-session.md#session-motion).
One volatile function change suffices for the measured model profile;
the 39 / 38 distinct visible sources require per-input diagnostic
encoding. Neither a hardware test nor a stock firmware capability.

**Stage 42 · [direct recording without HDMI](experiments/nikon-direct.md).**
An explicit, repeatable one-byte change in guest RAM, not an edit to
Nikon code. [Matrix lifetime vs RGB lifetime](experiments/nikon-direct.md#direct-rebuild)
explains why the first setup alone is insufficient. [Three attributed
log sources](experiments/nikon-direct.md#direct-card) in a single MOV
per build; the other 15 presentations are not attributed. No claim
of a physical or continuous recording.

**Stage 41 · handoff across producer loss.**
[One-miss matrix and guarded service](experiments/nikon-avc-worker.md),
[manager drain, dispatcher gap and restart](experiments/nikon-manager-gap.md),
[paired queue and bank ledger, clock and startup policy](experiments/nikon-input-gap.md).
The full 162R shortage precedes F1 by more than one measured
bank interval. A conditional retry path is not a live handoff.

**Stage 40 · mode 10 to card.** [Selection vs actual launch](experiments/nikon-launch.md),
[ordinary cache vs log setup and refresh](experiments/nikon-mode-color.md)
and [phase, ownership, file and counterexamples](experiments/nikon-mode10.md).
The software selector and uploader are compatible on copies. No
mode-10 log image was verified in those closed guest recordings.

**Stage 39 · alternative routes.** From [saved 0100 and timer](experiments/nikon-output.md)
to [actual selection, sink and color inheritance](experiments/nikon-routes.md).
[Mode and job tables, successful queue copies and plane reuse](experiments/nikon-reroute.md)
separate another producer from another log source. See the
[route map](nikon/native-profile-lifecycle.md).

**Stage 38 · panel state versus recording.** [Original input, guarded
send and card verdicts](experiments/nikon-panel.md) separate a stored
DisSvC value from a delivered event. [External candidates](nikon/native-comparison.md#panel-sources)
are not evidence of physical input behavior or internal encoding.

**Stage 37 · display decision during REC.** The
[event queue and worker](experiments/nikon-display-dispatch.md)
explain the delay before the [late 3300 test](experiments/nikon-display.md).
The [packet and file audit](experiments/nikon-display-frames.md)
tests the second source in the very same C1.62 record guest. Compare
the [mechanism map](nikon/native-profile-lifecycle.md) and
[external evidence](nikon/native-comparison.md#stage-37--what-a-single-idr-can-establish).

**Stage 36 · same mode, different lifetime.** Follow the
[original field comparison](experiments/nikon-decision-compare.md),
[registration, release and new command](experiments/nikon-decision-graph.md),
[Y/C generations](experiments/nikon-decision-frames.md) and
[coded versus presented sources](experiments/nikon-decision-file.md).
The [source comparison](nikon/native-comparison.md#stage-36--source-identity-versus-encoder-activity)
distinguishes captured pointers and counters from card evidence.

**Stage 35 · why the second group is absent.** Start with the
[cold control and row audit](experiments/nikon-overlap.md#overlap-w8-rows),
then the [display update](experiments/nikon-stream-cfg.md) and
[consumer boundary](experiments/nikon-stream-boundary.md). Loss
of a fresh W1 and failure to stage another IDR have different
witnesses. The [internal key](experiments/nikon-stream-stop.md)
is not an already queued STOP. A [single packet shift](experiments/nikon-stream-wire.md)
separates input timing from teardown; the [paired comparison](experiments/nikon-stream-order.md)
separates admission order from image exposure. See the [external
ledger](nikon/native-comparison.md#stage-35--queue-ownership-and-stop-acknowledgements)
for hardware reports versus simulation.

**Stage 34 · one original-START guest image, not continuous video.**
[Producer lifecycle](experiments/nikon-producer.md) corrects the
unqualified gap claim in #99. [Streaming dispatcher](experiments/nikon-job-route.md)
separates the graph template, registration and card eligibility.
[C1.62 O](experiments/nikon-overlap.md) admits before log clears and
delivers FE155 after it clears, with measured N-Log still applied.
C1.70 S admits Off. The file is real guest output; sensor, pixel
engines and AVC are modeled. See the [evidence map](nikon/native-profile-lifecycle.md).

[Native profile lifecycle](nikon/native-profile-lifecycle.md) ·
late connection retry and the STOP output request are different
[original paths](experiments/nikon-output-request.md). A
[matched queue trace](experiments/nikon-lifecycle.md#lifecycle-gate)
identifies the inhibited application and direct restart. The
[START control](experiments/nikon-start-inheritance.md) isolates the
metadata copy from ongoing frame preparation. No log admission in those arms.

[Native N-Log pixel delivery](nikon/native-nlog-pixel-delivery.md) ·
one observed software IDR in a conditional session on each build.
[Actual REC state](experiments/nikon-rec-state.md) is a different
experiment: admission without log, or log without admission. Neither
a 3024-byte row nor an AVC command proves fresh log recording.

[Internal N-Log feasibility](nikon/internal-nlog-feasibility.md) separates
the stock REC veto, the FHD image/encoder command intersection, hardware
unknowns and the guest writer. Start with the [upper recheck](experiments/nikon-recheck.md)
and [job 9 quartet](experiments/nikon-route-scope.md), not a long recording.

The original November 2026 notes concern C1.70 unless a section names
both C1.62 and C1.70. Start with [current results](STATUS.md) and the
[dual-build movie replay](experiments/avc-stop-pending.md#avc-output-lane0)
for the later work. This document describes offline analysis. It is not an installation guide or a recovery procedure.
The research goals include more flexible in-camera color and custom looks,
investigating user-supplied 3D LUTs, and internal N-Log 10-bit recording. Host-side color tests are [available](experiments/host-tone-fit.md); custom
in-camera LUTs and internal N-Log 10-bit recording have **not** been
demonstrated on hardware. In the offline model, [fresh recording](experiments/nikon-live-recording.md)
and [software 10-bit MOV](experiments/nikon-depthwriter.md) use the
original writer with a diagnostic color and encoder path, not stock
N-Log admission. See the [research plans](../README.md#research-directions-and-contributions).
Higher bitrate, HDMI output depth, HDMI RAW activation and internal 10-bit
encoding are separate questions.

The [two-owner release trace](experiments/nikon-fence.md) and
[W8 quartet audit](experiments/nikon-supply.md) separate a missing
fourth input from an already eligible group awaiting the builder.
[Per-picture CMD replay](experiments/nikon-command-order.md) separates
the programmed object, actual W1 read, intact W8 source and decoded
order. [PCM producer timing](experiments/nikon-pcm-lifetime.md) puts
the stale copy before RX cancellation, not after it.

The [original ownership timeline](experiments/nikon-ledger.md)
and [command latch](experiments/nikon-model.md) distinguish acquisition
from coded order. Chronological W1 ownership can agree on both builds
without continuous fresh data. The [PCM experiment](experiments/nikon-pcm-markers.md)
likewise distinguishes exact duration from valid source samples.

The current [single active developer](experiments/nikon-active.md)
and [programmed-pair route](experiments/nikon-handoff.md) instead
use the actual streaming windows. The [wider model](experiments/nikon-word-route.md)
retains low information bits through the modeled IIP without an
additional box scaler. The [spatial](experiments/nikon-spatial.md)
and [exposure](experiments/nikon-exposure-profile.md) controls show
why neither exact decode nor retained tables prove physical fidelity.

## Evidence conventions

- **Static:** decoded instructions, literals, initial data and call relationships.
- **Emulated:** original instructions executed with specified synthetic inputs
  and explicit stubs. This proves that isolated path under those assumptions.
- **Hardware-reported:** a third-party report, not independently reproduced here.
- **Inferred:** plausible interpretation, not established component identity.
- **Unverified:** a remaining gap; absence of a discovered write is not proof that
  no other path writes persistent state.

Function pointers have their Thumb bit set; instruction addresses below are even.
`LSLS x,#n` followed by a sign test examines original bit `31-n`. For example,
the `LSLS #0x12` in `0803C5C4` tests event `0x2000`, not `0x40000`.
Raw address matches and function-name strings alone are not control-flow evidence.

## Inputs, provenance and reproducibility

| Input | Size | SHA-256 | Load base |
| --- | ---: | --- | --- |
| Z6_2_0170.bin | 49002888 | `5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d` | Container |
| eg1850_mas_01700.bin | 38750138 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `10020000` |
| eg1850_sla_01700.bin | 8832194 | `3fd8c2cbdf57fadb03f6d69b596b58a8703efdd61ae82572d5afeea0241a9ed5` | `10020000` |
| ex1850_012000.bi.bin | 524290 | `9c65cad554ed02f83d37fbc825a8eb9efe79e3f32f98894dd5dd73edee416983` | `08000000` |

All five module CRCs and the C1.70 container CRC passed. The original firmware
is not distributed. Other module metadata is in
[modules.json](../work/analysis/modules.json). EX reset vectors are
SP=`20000C08`, reset=`080002B5`; the footer includes version `01.20.00`.

[Pinned source metadata](../work/vendor/sources.json) identifies the reviewed
WonderLantern primitives used for local extraction. Recovery used zero/FF padding
observations, frequency inference for five missing indices, published table
fingerprints, and CRC validation. This is not a signature bypass or an updater test.
No modified update image has been produced.

`ExFirmware.initial_ram()` executes the seven original scatter-load copy,
decompression and zeroing routines from the table `080038CC..0800393C`.
In particular, initialized EX data is compressed; simply copying the ROM bytes
at `08051BA4` does not reproduce initialized RAM. The resulting RAM digest is
recorded by the EX scripts. The inspection helpers enforce input hashes.

### Executable checks

| Script | Scope / checks | Explicit exclusions |
| --- | --- | --- |
| [analyze_bitrate.py](../scripts/analyze_bitrate.py) | 204 selectors + 60 parameter-pipeline cases | Sensor, codec hardware, actual SPS, card recording, heat/stability |
| [analyze_ptp.py](../scripts/analyze_ptp.py) | Eight outer tables, 175 subcommands, four gate cases, identity branch, eight address filters, two memory transfers, ten video getter cases | USB, full boot, physical capability sources; optional local device snapshot is off by default |
| [analyze_service_recovery.py](../scripts/analyze_service_recovery.py) | Ten transition cases + six F002 cases | Low-level cleanup hardware and physical recovery |
| [analyze_config_read.py](../scripts/analyze_config_read.py) | Nine preflight, five read, two commit-dispatch, two packet cases | Real region descriptor, USB and physical NVRAM commit |
| [analyze_ex_service.py](../scripts/analyze_ex_service.py) | 14 EX/master exchange cases | Callback side effects, scheduler and actual transport |
| [analyze_ex_peripherals.py](../scripts/analyze_ex_peripherals.py) | Nine region1 cases, eight charger fault-predicate cases, three isolated region6 cases | Real I²C, GPIO, timer clocks, device power-on reset |

JSON outputs are under [work/analysis](../work/analysis). Counts describe cases,
not independent proofs of whole-camera safety. Some cases deliberately inject
failure. A passing assertion can confirm a problematic behavior.

## Internal video and bitrate

The master/slave bitrate tables are byte-identical: 34 records, 32 bytes each.

| Item | Master | Slave |
| --- | --- | --- |
| Table | `1091D594` | `101DCB08` |
| Selector | `10523D08` | `101089F4` |
| Getter | `10523E0A` | `10108AF6` |
| Encoder constructor | `104BE39A` | `100A2322` |
| Level threshold literal | `104BE72C` | `100A26B4` |

Maximum/average bitrate fields are at record offsets `+14/+18` hexadecimal.
4K 30/25/24p High uses rows 4/6/8. The first 28 bytes of Z6 II records 4–33
match the 30-record Z30 C1.20 table, whose stride is 28. Z6 II has an extra field
and two processor modules; the Z30 patch is not directly transferable.

| Configuration | Maximum / target average, Mbps | Selected Level parameter |
| --- | --- | --- |
| Stock | 144 / 120 | 51, corresponding to 5.1 |
| Candidate evaluated in emulator RAM | 156 / 140 | 51 |
| Z30 analogy | 200 / 168 | 61, corresponding to 6.1 |

The original code shifts bitrate by ten bits. Its threshold is `156250`, so
the 4K branch selects Level 61 at a maximum of at least 160,000,000 bit/s.
These are configuration values, not measurements from video. The 4K 50/60p
branch halves its 360/300 values before configuring a separate encoder;
it was preserved in all evaluated candidates.

Versions 1.02, 1.10, 1.60, 1.62 and 1.70 passed container/module CRC checks.
Their ten EG-module tables and threshold values matched. See
[version_comparison.json](../work/analysis/version_comparison.json).
Windows EXE packages were read as RAR SFX archives, not executed.

### HDMI-related state is not internal 10-bit support

Original getter execution establishes these mappings:

| PTP property | Internal source | Mapping |
| --- | --- | --- |
| `D0BF` | `126E`, `12A4` | `0/0→0`, `1/0→1`, `0/1→2` |
| `D0CC` | `126D` | Internal `0→PTP1` (HDMI 10-bit), `1→PTP0` (8-bit) |
| `D0BB` | `1688`, `16BF` | Returns one if either flag is one |

The unresolved video task is tracing these settings through ISP output format,
encoder input/format negotiation and the internal recording pipeline. No
internal 10-bit stream, N-Log card recording, or applicable codec patch is proven.

### AVC configuration, SPS templates and derived video state

The next offline pass is reproducible with
[`analyze_video_path.py`](../scripts/analyze_video_path.py); its captured results
are in [`video_path.json`](../work/analysis/video_path.json). The findings below
separate instruction execution, bitstream syntax and hardware interpretation.

**Configuration to register writer, emulated:** master constructor fragment
`104BE3B8..104BE5C0` and slave `100A2340..100A2548` were run with six controlled
input sets each: three 4K bitrate configurations and three synthetic FHD/HD
cases. The profile-like byte at config `+60` remains **100**, while the already
known Level byte at `+61` changes independently. The inspected profile and
candidate depth fields therefore stay constant across these bitrate cases.

The writer prefixes `104BE748..104BE976` / `100A26D0..100A28FE` forward the
configuration to intercepted register-write calls. Static tracing of the
master primitive `104D9AE8 → 1051F25A` fixes its hardware base at `24070000`.
No writes were delivered to hardware. Reviewed constructor fields start with
`A5` markers, so assertions about zero values check actual initialization;
other synthetic configuration fields start zero. The two modules give identical
captured results for all twelve input cases and ten packing-marker cases.

| Configuration | Observed packing | Interpretation boundary |
| --- | --- | --- |
| `+60:u8=100`, six words `+48..5C=0` | register `E30`, low byte and bits 8–13 | Strong match to AVC profile_idc and constraint flags, supported by the SPS below; hardware register names are inferred. |
| `+61:u8` | `E34` | Existing Level selection remains separate from profile/depth. |
| `+70:u32=0`, `+74:u32=1`, `+78/+79:u8=0/0` | `E48 = (word70<<15) \| (word74<<10) \| ((byte78&31)<<5) \| (byte79&31)`; result `400` hex | The last three fields strongly resemble chroma format and luma/chroma depth-minus8. Actual hardware interpretation and accepted formats remain unproved. |
| `+F=5`, `+10:u32=1`, `+14/15/16=1/1/1` | inspected writer produces `E68=3701`, `E6C=0101` hex | Consistent with VUI fields; stream metadata is not proof of a pixel transform or color accuracy. |

Markers in bytes `78/79` confirm independent five-bit packing, including masking
of higher bits. They do not test 10-bit encoding. Bytes `7A..7F` go to other
registers and are **not** all labeled bit depth. Likewise config `+8`, which can
be 0 or 2, is not established as an 8/10-bit input-format selector.

**SPS templates, selected and parsed:** the real selector `104A441E` chooses
three embedded SPS/PPS pairs. Parsing their AVC syntax establishes
profile_idc 100 (High), chroma_format_idc 1 (4:2:0), and both depth-minus8 values 0
(8-bit). Each describes coded 1920×1088 cropped to 1920×1080, with Level 51 (5.1).
VUI signals full-range 1 and primaries/transfer/matrix values 1/1/1. Timing pairs
are `(1001,60000)`, `(1,50)`, `(1001,48000)`.
Syntax reference: [ITU-T H.264, §7.3.2.1.1 and Annexes A/E](https://www.itu.int/rec/dologin_pub.asp?id=T-REC-H.264-202408-I%21%21PDF-E&lang=e&type=items).

| Settings index | SPS address / length | PPS address / length |
| --- | --- | --- |
| 7 | `108ABFE4` / 24 | `108ABFD8` / 4 |
| 8 | `108ABFFC` / 25 | `108ABFDC` / 4 |
| 9 | `108AC015` / 24 | `108ABFE0` / 4 |

These are **not universal headers for every video mode**. Static tracing of
`104A7C60` shows it first taking the supplied headers, then replacing them only
in the examined branch with settings `[66]==1` and `[67]` in 7/8/9, through
`104A7D02 → 104A5218 → 104A441E`. Copies occur at `104A7D0C/104A7D16`.
The selector was emulated for all three entries plus an invalid-index no-write
case; the enclosing recording pipeline and actual video output were not run.
The bounded parser stops after VUI timing and is not a full conformance checker.

**Derived video-state callbacks, emulated:** `1033A8B6` queues property `1688`;
`1033A98C` queues `16BF`. These are the two flags read by the existing D0BB getter.
Their records at `11906FA0/11906FB8` are associated with `126E/12A4`. Thirty synthetic
callback cases exercise gate/override behavior, unchanged-value suppression,
and a queue-failure result. A nonzero byte at argument offset `C` suppresses the
ordinary value in both callbacks; the first has an override and the second a
veto. The first argument word being 1 and the computed value equaling word 2
suppresses queueing. Queue failure still leaves the inspected change marker
set, so that marker alone does not establish successful application.

Upstream argument construction and the asynchronous consumers are not modeled.
The gate is deliberately **not** identified as a particular HDMI, sensor or
recording condition. These callbacks establish separate derived state, not a
working internal N-Log switch.

The remaining decisive work is the ISP output/pixel-buffer format, how the
actual encoder accepts that input, and where the N-Log transfer is applied.
Changing SPS/VUI labels or a menu guard would not prove those capabilities.
The [Nikon guide](https://nps.nikonimaging.com/technical_info/technical_solutions/z7_2_z6_2_tips/filming_n-log_footage/)
documents external HDMI N-Log; the new offline evidence does not extend that
claim to internal recording, nor prove that an extension is impossible.

### Frame descriptors at the AVC driver input

The C1.70 master passes two independently supplied addresses per frame entry
to the AVC driver. The driver setup also reserves two address slots spaced
12,441,600 bytes apart for 3840 × 2160. This spacing equals the footprint of a
tightly packed 8-bit 4:2:0 frame. The roles of those two slots (for example,
input or reference surfaces) remain open. They form a separate register pair
from the two addresses per frame entry described below.

**Frame submission.** The caller at `10488CEC` copies a 28-byte source
record into a 32-byte queue entry and submits it at `10488D06`. On the
consumer side, `10488228` copies that entry to the stack. Starting at
`10488238`, the adapter builds a 20-byte record. It checks that the two
16-bit pitch-like fields (source offsets 2 and 4) match and that the field at
offset 10 fits within each. It adds the same 16-bit displacement at offset 14
to the two independent bases at offsets 20 and 24. These source offsets are
decimal. The adapter and its checks were executed with synthetic entries.

The ring (`104A50EA` / `104A518C`) carries the 20-byte records to
`104A46E6`. The normal path groups three records, calculates
`(rows × pitch × 3) >> 1` for each, and supplies a size and two addresses
per record to descriptor builder `104D9CC4`. Here “rows” names the field at
source offset 12. “Pitch” names one of the equal fields tested by the adapter.
These names describe their arithmetic role. The code at `104BEE26` passes
each address to register offset `0x43C` after selecting its index via
`0x438`. In the checks, the pair for each input was recovered in order,
including after a ring wrap and the three-record reorder selected by group
field 3.

| Controlled case | Rows × pitch in synthetic descriptor | Computed size | Distance between setup slots |
| --- | --- | ---: | ---: |
| 3840 × 2160 | 2160 × 3840 | 12,441,600 | 12,441,600 |
| 1920 × 1080 | 1080 × 1920 | 3,110,400 | 3,133,440 |
| 1280 × 720 | 720 × 1280 | 1,382,400 | 3,133,440 |
| 1920 × 1080, padded input | 1080 × 2048 | 3,317,760 | — |

**Setup slots.** In `104A4CD0` the firmware selects the encoder dimensions
and populates two addresses from a common base before calling `104BE682`.
Following the stored pointer into writer fragment `104BEF12..104BEF2A`
produces register offsets `0x404` and `0x408`. The FHD and HD setups share
the same spacing, numerically equal to 1920 × 1088 × 3/2. Using that spacing
alone to infer an active frame format would give a misleading result for HD.

[Reproduce the nine cases](../scripts/analyze_frame_input.py) with the
original master image. Four submission batches of three records, three setup
families, and two rejected geometries exercise the paths above. The harness
replaces memory-copy/clear routines, synchronization, allocation, active-bank
lookup and register writes. During slot setup it captures the geometry passed
to the encoder configuration constructor. Pixel memory is left unmapped.
The producer of the values inside the original 28-byte record is traced in
the two-version comparison below. Component order and placement of the N-Log
transform remain unresolved.
Three static upstream submission call sites are `1026B232`, `102C940C` and
`102C944A`, each passing a record starting at offset `0x18` in an upstream
object.

### Who supplies the 4K frame planes

Both stock EG masters build a pair of plane addresses within one frame allocation
on the traced pooled route. Selector 2 reads **3840 × 2160** from each build's
own ROM dimensions table. Selectors 0 and 1 read 1280 × 720 and 1920 × 1080.
The 4K pool has **13,028,352 bytes per slot**. A full uncompressed 10-bit
4:2:0 picture needs at least **15,552,000 bytes** (3840 × 2160 × 1.5 × 10/8),
before padding. A P010 frame needs 24,883,200 bytes. Both exceed that slot.
This bound applies to the data crossing this particular interface.

| 4K constructor result | Pooled object, tag 2 | General object, family 1, tag 1 |
| --- | ---: | ---: |
| Active width × height | 3840 × 2160 | 3840 × 2160 |
| Both pitch fields, storage rows | 3984, 2176 | 3840, 2176 |
| Second plane base minus first (bytes) | 8,685,312 | 8,355,840 |
| Initial horizontal displacement | 128 | 0 |
| Span returned by the tag-dependent size calculation (bytes) | 13,019,904 | 16,711,680 |
| Capacity established from the pool setup (bytes) | 13,028,352 | Unknown |

The pooled constructor aligns the first base to 512 bytes. It puts the second
plane at `align256(first + pitch × (storage_rows + 4))`. The tag-dependent
size calculation adds half a plane for tag 2 and a whole plane for tag 1.
For the general case the first plane occupies `3840 × 2176` bytes. Even
active luma alone at ten independent bits per pixel needs 10,368,000 bytes,
which exceeds **both** inter-plane distances. The general case's larger
total span does not change that first-plane bound. These sizes fit ordinary
8-bit luma with 4:2:0-like or 4:2:2-like storage respectively. Component
ordering, interpretation of every format bit and pixel values are unmeasured.

| Role in the master | C1.62 | C1.70 |
| --- | --- | --- |
| Pool setup / indexed slot lookup | `103090B8` / `1029A1AA` | `103098F0` / `1029A3D6` |
| Pooled frame constructor / general constructor | `10308FE4` / `103044C4` | `1030981C` / `10304CFC` |
| Job 0x10 builder / address serializer | `102B8818` / `102BF006` | `102B8BCC` / `102BF3BA` |
| Job worker / handler for message `42193009` | `103B3820` / `103B369A` | `103B457C` / `103B43F6` |
| Per-port dispatch / channel register writer | `103BE9DA` / `103BF3AE` | `103BF776` / `103C014A` |
| Submit calls for context fields `+A8`, `+408`, `+440` | `1026B0F6`, `102C9058`, `102C9096` | `1026B232`, `102C940C`, `102C944A` |

**From the buffer pool to the image-processing job.** In C1.70, the
`+A8` pool registration at `10264430..1026443E` and the `+440` pool
initializer at `102CDB2A` both reach `103099F2 → 1030981C`. The pool
objects are later obtained through `102CE4AC`. One source for `+408` is
`103054C8 → 10304CFC`. These links are static. Other code can replace
the object in `+408`.

For `+440`, the caller at `102C73D0` takes its input from a copy of
the `+408` object and assigns `+440` to one of two job outputs. It clears
the destination displacement, dispatches job `0x10`, waits on a completion
event and sets the object's flag at `+14`. In a separate branch at
`102C8706`, `+408` itself becomes the first job output. The job builder
serializes both plane bases for its selected destination. The worker receives
an 18-entry job through message `42193009`. In the initialized table, entries
0, 9 and 17 reference the input and the two output descriptions. The channel
writer transfers both pitches to bank offsets `+10/+14`, active dimensions to
`+20`, and plane bases to `+24/+28`. The following two address words are
zero in the tested cases. All register offsets here are hexadecimal.

**What ran.** The [two-build reproducer](../scripts/analyze_frame_producer.py)
rejects unexpected master hashes. It runs the original constructors, slot
arithmetic (including wraparound), selected job routing, the complete job
builder with a synthetic tile configuration, worker case selection, port
serialization, and the three submission handlers up to their common queue
and AVC adapter. The CPU executes these as
bounded fragments. Mode and gate inputs, allocator base, tile setup and
channel assignment are fixtures. The job table starts from each ROM's own
scatter-load data. Clear/copy helpers are modeled, address translation uses
an identity fixture and register writes land in emulator RAM. Channels 3 and
12 exercise the port writer. For tags 2 and 1 it emits control words
`09000201` and `09000001` respectively in these cases. The physical channel
assignment and the hardware meaning of bit 9 remain open. Pixel memory stays
unmapped throughout.

Run `python scripts/analyze_frame_producer.py` with the local C1.62 package
and the extraction setup described in the README, or pass the extracted
`eg1850_mas_0162a` as the positional argument. The C1.70 input defaults to
the same master as the earlier frame-input trace. The script prints both
sets of measurements and checks them for equality.

The strongest current conclusion is that ordinary full-precision linear
10-bit planes cannot fit the examined 4K layouts. The code identifies the
software job that configures the writes. The actual bus master, sample
precision earlier in the ISP, proprietary packing or extra surfaces, and
the active route for every 4K frame rate still need independent evidence.
The following comparison resolves a shared processing job and follows its
HDMI and pooled card surfaces to their respective consumers.

### Where HDMI and card recording diverge in 4K

**Result for C1.62 and C1.70.** Both original EG masters select the same
layouts and routing for the tested 3840 × 2160 configuration. With HDMI 10-bit
and N-Log selected, the common image-processing job describes a wide input
and a wide HDMI destination. Its card destination already has too few bytes
per line for ordinary, uncompressed 10-bit luma. The same card plane addresses
reach the AVC input adapter. This places the precision bound at or before the
write to the card surface. The instructions examined describe buffers and
configure processing. The numerical operation that produces their samples
remains unknown.

| Surface | Firmware fields `YCbCrFormat, DataFormat` | Y / C bytes per line | `AddressC − AddressY` | Y / C addresses in one emulated allocation |
| --- | --- | --- | ---: | --- |
| Shared source, 4030 × 2266 | `1, 2` | 6048 / 6048 | 13,704,768 | `60000200 / 60D12040` |
| HDMI 4K, 10-bit with N-Log | `1, 2` | 5760 / 5760 | 13,045,248 | `58000200 / 58C71000` |
| HDMI 4K, 8-bit control | `2, 0` | 3840 / 3840 | 13,045,248 | Same bases for the same allocation |
| Card 4K, pooled output | `2, 0` | 3984 / 3984 | 8,685,312 | `50C6CC00 / 514B5300` |

Addresses in the last column are hexadecimal fixture values. At runtime
each output gets its own allocation, with Y rounded up to a 512-byte boundary.
The gaps above recover C from Y. Both outputs describe 2176 storage rows and
2160 active rows. Nikon's own diagnostic code supplies the field names by
reading offsets `+0/+1`, `+2/+4` and `+14/+18` (hex) in a 28-byte record.
The experiment executes those reads up to the formatter. The equal HDMI
plane gap across depths shows why the gap alone cannot identify the format.

**Where the paths split.** The stock mode selector returns `0x17` for the
tested configuration, which maps to job `0x0A`. Its builder uses 28 entries
from the firmware's initialized table. Input entry 0 comes from context
`+94`, card entry 21 from `+A8` and HDMI entry 22 from `+A0`.
The following paths use logical node IDs in hex. The table indices above
are decimal.

| Destination | Directed links in the job table |
| --- | --- |
| HDMI | `01 → 02 → 03 → 05 → 07 → 09 → 0B → 0F → 14 → 17` |
| Card, first path | `01 → 02 → 03 → 05 → 0D → 10 → 15` |
| Card, second path | `01 → 02 → 04 → 06 → 0E → 11 → 15` |

Node `05` explicitly lists successors `0D` and `07`. The second card path
branches at `02`. The port parser resolves the last links to the card and
HDMI destinations and reads their assigned channels. The builder programs
width-minus-one values 3983, 3983 and 3839 at those three preceding ports.
The output enables are separately gated. This is the topology available to
the job. Simultaneous physical card recording and 10-bit HDMI output, and
the active path for each commercial frame-rate setting, remain unverified.

For independent inspection of the C1.70 pool assignments, `10264542..4E`
loads a source into `+94`, `1026447A..84` supplies `+A0` and
`102645A8..B2` supplies `+A8`. The reproducer supplies separately allocated
objects at those fields, then runs the stock snapshot, job dispatch and
builder. The mode fixture sets context byte 0 to 1, bit 2 at `+AC`, and
the three bytes at `+4D4` to `02 02 04`.

**Following the outputs.** For the ordinary depth callback inputs, property
`126D` publishes effective depth `16A5`, and the snapshot places it at
`+46C` in the mode context. The curve flags occupy separate bytes. Changing
N-Log or HLG at fixed depth left the measured surface layout unchanged.
In HDMI output 1, modes 2 and 3 carry both bases and tag 1 (10-bit)
or 4 (8-bit) through the ring and into the display driver. With zero crop,
the driver writes the same Y/C addresses to bank offsets `+210/+220` and
the same pitches to `+240/+250`. Nonzero crop exercises a further difference.
At origin (2, 3), tag 1 advances both bases by 17,283 bytes. Tag 4 advances
Y by 11,522 and C by 3,842 bytes. These are offsets within a modeled register
bank with base `20140000` and a zero driver displacement.

For the card object in this job, submission through `+A8` carries both
bases plus its 128-byte displacement, with both pitches still 3984. A row
of 3840 independent 10-bit luma samples needs at least 4800 bytes. The wide
HDMI stride establishes storage capacity. Its precise bit packing, the
significance of the low bits, and the location of the N-Log transfer require
separate evidence. No pixel values were observed.

| Reproduction landmarks (EG master) | C1.62 | C1.70 |
| --- | --- | --- |
| Depth callback / snapshot depth read | `10339EDE` / `103548F4` | `1033A852` / `10355830` |
| Shared input / HDMI surface constructor | `10307E58` / `103086A2` | `10308690` / `10308EDA` |
| Mode selector / mode-to-job map | `103150B8` / `10264826` | `10315A2C` / `10264962` |
| Job dispatcher / builder | `102BB0A8` / `102B9AEE` | `102BB45C` / `102B9EA2` |
| Port parser / node ID resolver | `103B55AC` / `103B615C` | `103B6308` / `103B6EB8` |
| HDMI packet builder / lower display driver | `1026A446` / `104D98AA` | `1026A582` / `104DD19A` |
| Card submit call / AVC input adapter | `1026B0F6` / `10487368` | `1026B232` / `10488238` |

Run `python scripts/compare_hdmi_card.py` with the same local images as the
frame-producer experiment. The script verifies both master hashes, runs
bounded Thumb routines and compares the resulting records for equality.
Allocation bases, ordinary property inputs, job enables, synchronization
and register banks are modeled. The ring stores and retrieves the actual
emulated payload. Pixel memory stays unmapped. The JSON printed to stdout
includes plane addresses, node paths and control runs.
[Two-build reproducer](../scripts/compare_hdmi_card.py)

### Precision controls before card output 15

**The strongest candidate for narrowing the card signal is the last IIP
processing port on each card branch.** These are logical node `10` after
`05 → 0D` and node `11` after `02 → 04 → 06 → 0E`. Both are type
`0A` and feed terminal `15`. In the 10-bit configuration their command
records carry 4 in bits 7–4 of word `+68`. The equivalent port `14`
before HDMI terminal `17` carries 0. Both original masters produce the
following results. All node IDs and offsets are hexadecimal.

| Mode fixture | Selected mode | Job `+7CC` | Range and midpoint fields | `+68[7:4]` card `10 / 11` | `+68[7:4]` HDMI `14` |
| --- | --- | ---: | ---: | ---: | ---: |
| Ordinary 8-bit | `10` | 0 | 255 / 128 | 0 / 0 | 0 |
| Ordinary 10-bit | `11` | 1 | 4095 / 2048 | 4 / 4 | 0 |
| 10-bit with N-Log | `17` | 1 | 4095 / 2048 | 4 / 4 | 0 |
| 10-bit with HLG | `1B` | 1 | 4095 / 2048 | 4 / 4 | 0 |

**From the fork to the card.** Nodes `03/04` receive four values of
4095 at offsets `+44..+50` in the wide configuration. Node `05` has
links and a null settings pointer in this table. The two card paths then
pass through `0D/0E`, each with a midpoint of 2048 at `+34` and
limits of 4095 at `+48/+4C/+50`. The final ports `10/11` and their
HDMI counterpart `14` still have 4095 at `+58/+60`. The card-specific
field of 4 appears alongside those wide limits. Forcing just `job+7CC` to
zero in a copy of the N-Log job changes the range to 255, the midpoint to
128 and both card fields to 0 while the surface formats and pitches stay
fixed. Changing tile geometry in a separate control preserves the 4/4/0
result.

**Delivery to the IIP.** The original allocator, with all modeled channels
idle, assigns `35/36/37` to ports `10/11/14`. Their parser retains the
field at `+68` and resolves the respective terminal channel numbers to
`1/1/2`. The driver submits the actual command-record pointers at
`201009D0`, `201009F0` and `20100BB0`. The firmware identifies the
peripheral through its interrupt number `0x66` and the corresponding name
`IIP`. Marking terminal channel 1 busy moves the card and HDMI terminals
to 2 and 3. These assignments describe the specified occupancy fixtures.

At terminal `15` the storage control word is `09000201`. For wide HDMI
it is `09010001`. Varying the surface fields one at a time isolates
`DataFormat` in terminal control bits 18–16 and `YCbCrFormat` in bits
11–8. The other twelve channel words stay fixed in that test. The 3984-byte
card stride and the addresses passed to AVC give independent evidence of
the final storage width.

**Interpretation.** The 4095 maximum, 2048 midpoint and card-only value
of 4 fit a four-bit reduction from a 12-bit working representation to 8-bit
storage. The traces identify the command field and the ports that receive it.
A register definition or a known pixel ramp through this block would be
needed to establish that the field implements a right shift, how values
are rounded or dithered, and how many incoming bits carry image information.

**Does this job select the N-Log curve?** Switching only the curve flags
at 10-bit depth changes the selected mode among `11/17/1B`. All three
select job `0A`. Within each firmware version the complete builder produces
identical bytes throughout the contiguous 3272-byte settings region from
the input-port record to the start of the node table. The 8-bit, forced-flag
and different-tile controls each produce a detectable difference. The
three posted 160-byte port records also match in full across those curve
modes. External data referenced by pointers, earlier image processing and
downstream HDMI processing can carry their own curve settings.

| Landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Complete job builder | `102B9AEE` | `102B9EA2` |
| Select maximum and midpoint | `102B9E24` | `102BA1D8` |
| Set first output field at `+68` | `102B9FE6` | `102BA39A` |
| Type-0A parser / channel allocator | `103B55AC / 1038A870` | `103B6308 / 1038B584` |
| Type-0A driver / command pointer submitter | `103BF622 / 103BF860` | `103C03BE / 103C05FC` |
| Terminal channel writer | `103BF3AE` | `103C014A` |

The two reproducers use the same local inputs as the HDMI/card comparison.
The CPU executes the complete job builder, the channel allocator, the three
output parsers and the driver paths to modeled registers. Tile storage,
scheduler occupancy, three resource/event calls in the parser and three
synchronization calls in the driver are fixtures. Pixel data stays unmapped.
The stock availability of simultaneous 10-bit HDMI and card recording remains
outside this experiment.
[Branch and command trace](../scripts/trace_card_branches.py) ·
[IIP identity and terminal format controls](../scripts/trace_card_format.py)

#### Where the N-Log selector reaches image settings

The registered callbacks convert `126E` (N-Log) and `12A4` (HLG) into
effective properties `1688` and `16BF`. In both versions a 222-property
snapshot places the results at context bytes `+46E/+46F`. Three consumers
help narrow the search for the transfer that maps input light to output code.

| Consumer | Result with ordinary 10-bit / N-Log / HLG | What can be attributed to it |
| --- | --- | --- |
| Image-parameter records | With their gate open, two record builders produce enum 0 / 1 / 2 at `+57` or `+7A`. Both normalize it to byte `+20`. A tested consumer selects table set 2 / 3 / 3. | It distinguishes wide-curve operation from ordinary video. N-Log and HLG select the same three ROM pointers. Closing the gate produces enum 0. |
| Picture-profile selector | Selector 0 / 2 / 3. The N-Log and HLG overrides use distinct 20-byte records over profile ID 1, named `STANDARD`. Only bytes 3–5 differ, with `80 80 80` for N-Log and `84 82 82` for HLG. | The override record discriminates between N-Log and HLG. The effect of these bytes on pixel values remains unknown. |
| N-Log-specific scalar calculation | In a mode-6 fixture the N-Log flag selects a second scalar and a cap of 2048. Two input cases give 2048 and 1536 for N-Log, versus 768 and 1024 for HLG and ordinary video. | Its caller writes three 16-bit control values covering the scalar, a second factor and their product with eight fractional bits. The test establishes a numerical effect outside the shared job. |

| Landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Bulk property list reader | `103549D0` | `1035590C` |
| Normalized record table selector | `10365BB6` | `1036668E` |
| N-Log / HLG profile override records | `119D7FE0 / 119D7FF4` | `119F0930 / 119F0944` |
| Video-context profile conversion | `10274694` | `102747D0` |
| Scalar control calculation | `10224D2C` | `10224D74` |

The video-context profile conversion preserves the three differing override
bytes in output fields 4, 5 and 6 in both masters. This provides a specific
consumer for the values. Their role in a transfer curve remains unverified.

The point where an image sample acquires Nikon's N-Log code remains open.
Matching output descriptors can carry differently processed pixels. A
separate search checked the master **and** slave of each version for 196
exact sparse representations of Nikon's published transfer. None matched.
The grids have 17, 33, 65, 129, 257, 513 or 1025 knots, linear or squared
input spacing, upper reflectance 1 or 8, and little-endian 16-bit values
scaled by 1, 4, 16 or 64 with nearest rounding before or after scaling.
This test leaves other grids, piecewise coefficients and hardware tables open.
Reproduce it with `python scripts/check_nlog_tables.py --knots MODULE ...`
on the extracted EG images. The search checks each input against the public
hash manifest. [Mode and scalar trace](../scripts/trace_nlog_control.py) ·
[Curve table search](../scripts/check_nlog_tables.py)

#### Profile controls on the shared surface

**A profile setting reaches the MIPU driver that programs the shared 4K
surface.** In both masters its plane registers receive the same Y/C addresses
as input node `01` of IIP job `0A`, upstream of forks `02` and `05`. There is
also a separate curve-dependent lookup on the local display. Identifying the
forward N-Log transfer still requires a mapping from input light values to
output sample codes. These experiments executed control code with the pixel
planes unmapped.

**Which profile fields have an effect?** For the tested video modes the narrow
builder supplies a gate of 1. The wide builder reuses its processed record.
The three override bytes at offsets 4, 5 and 6 become `12,20,20` for N-Log
and `16,22,22` for HLG. The following values are decimal. Each independent
substitution starts from the same N-Log record and holds the other fields fixed.

| Profile field | Reader and observed effect |
| --- | --- |
| `+4` | Changing 128 to 132 selects table value 8 in place of 0. The subsequent signed index changes from 0 to 6 and the 16-bit parameter at `settings+430` from 0 to 30. Both MIPU instances pack this into bits starting at bit 8. With the low byte held at zero, the word changes from `00000000` to `00001E00`. |
| `+5` | Changing 128 to 130 changes the normalized value from 20 to 22. A reader tests the sign of `(value−20) × signed_control` and restores 20 when the product is negative. Closing the narrow-builder gate also restores 20 in the HLG fixture. Its isolated change leaves the measured MIPU word equal to zero. |
| `+6` | The N-Log and HLG indices 20 and 22 both return zero in the measured signed table. Changing the input to 144 reaches index 36 and adds 2, moving a separate control byte at `+18` from 54 to 56. |

The test fixes the narrow record's control at `+52` to 288 and enables the
wide packing step. The ordinary mode selects no forced picture profile. The
ordinary comparison row explicitly holds the preceding STANDARD preset.
[Profile reader and MIPU register trace](../scripts/trace_profile_readers.py)

**Which surface does MIPU receive?** The same MIPU worker takes the parameter
section at worker offset `+A0` and the plane descriptor at `+24`. In the
enabled case the original request builder takes `frame[+144]+93C` as its
settings block. The worker takes the section at `settings+380` and the driver
reads the field at `section+B0`. Closing the request's frame gate at `+64`
clears the settings pointer. Nikon's interrupt table identifies the two
instances as `MIPU_0` and `MIPU_1`.

Two independently executed consumers establish the plane identity. One
retrieves the frame object into `frame+94`, snapshots it and runs the IIP
builder to node `01`. The other assembles a MIPU request, puts the plane
pair into its worker and executes its register writes. For a populated pool,
the first consumer queues the object for the second. The second removes it
and copies its descriptor. With an empty pool both consult the static slot.
The comparison covers both allocation paths, both MIPU instances, modes
`17` (N-Log) and `1B` (HLG), and two allocation addresses per build.

| Per-instance setting | MIPU 0 | MIPU 1 |
| --- | --- | --- |
| Profile register | `20380DDC` | `203C0DDC` |
| Y / C plane registers, first slot in the tested bank | `20380488 / 20380498` | `203C0488 / 203C0498` |

With allocation `60000001`, MIPU and IIP both receive `60000200 / 60D12040`.
Moving the allocation to `62000001` moves both pairs to `62000200 / 62D12040`.

The emulator supplies heap storage, pixel allocation, synchronization and
the initial frame inputs. It executes the pool callbacks, descriptor copies
and plane-register stores. Matching both planes across allocations places
this profile control on a block associated with the pre-fork surface. Its
mathematical effect on the samples, the physical timing and the active
hardware instance in a particular recording remain open.
[Shared-plane reproducer](../scripts/trace_mipu_surface.py)

**Who reads the N-Log scalar?** A history keeps four 60-byte records. Two
gated readers look up the frame key. One returns the scalar and factor at
destination `+1B4/+1B6`. The other returns their fixed-point product at a
separate destination `+C8`. A second path packages the values and programs
registers associated with the `PPC_0…PPC_4` interrupt family. With the
independent Q8 factor fixed at 128, switching on N-Log changes the scalar
from 768 to 2048, the three words at `2006B374/378/37C` from 96 to 256 and
bits 0–10 of `2006B398` from 192 to 512. Keeping N-Log on and raising only
the factor to 192 gives 384 in all three words while the last field stays
512. The PPC connection to a particular Y/C surface remains unverified.
[Scalar, history and PPC register trace](../scripts/trace_scalar_readers.py)

**What reaches the displays?** A third registered property, `126F`, supplies
effective gate `1689` at context `+470`. With ordinary override inputs its
callback allows a requested value of 1 when N-Log or HLG is active. We
compared all 112 producer bytes and all 252 serialized bytes, including
three deterministically initialized padding bytes. Pixel addresses, 10-bit
depth and the other frame inputs were held fixed. Results below are deltas
against ordinary 10-bit video for the same mode. Each build ran all six packer
modes, three curves and two gate requests.

| Destination | N-Log | HLG |
| --- | --- | --- |
| HDMI, modes 2/3 | Identical producer record and packet for either gate request. | One byte changes from 0 to 1 at producer `+64` and packet `+E8`. The HDMI setting handler reads it. |
| Local outputs, modes 0/1 and 4/5 | With gate open, producer `+2B` and packet `+A8` change to 1. | The same byte changes to 2. For both curves, closing the gate restores the ordinary packet. |

With local style zero and an initially clear modeled register bank, the
enabled local path loads two banks, each with 32 12-bit entries for each
of three channels. At display output 0 the first bank matches between N-Log
and HLG, the second differs. The hardware writer issued 48 packed word
writes per bank. These local display tables can explain a change in what
the photographer sees. Their direction and the transfer delivered over
HDMI are separate questions.

HDMI also has a color configuration that can change independently of the
frame packet. Its command handler writes a key/value pair to state
`+1F4+4×key`. At key zero with packet style zero, changing state from 0 to 1
changes the two table indices from `(4,0)` to `(4,4)`. With packet style one
they change from `(1,2)` to `(3,6)`. All three curve selections give the
same pair at each fixed state and style. The origin of that command during
actual N-Log use remains open. Tracing its producer and the tables bound to
the MIPU request would further discriminate a shared transfer from an HDMI
output transform. [Display packets and lookup writes](../scripts/trace_display_curves.py)

| Landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Normalized profile reader / signed check of middle field | `103654BC / 10365C72` | `10365F94 / 1036674A` |
| Wide profile packer / MIPU register writer | `1035C524 / 1036E12E` | `102FA924 / 1036E92A` |
| Frame-source selection / MIPU request-surface selection | `102643EC / 10265066` | `10264528 / 102651A2` |
| MIPU plane submission / IIP job snapshot | `102E7302 / 1026A0DA` | `102E760E / 1026A216` |
| Frame-history writer / PPC register writer | `1037410C / 1020A2AA` | `10374908 / 1020A2AE` |
| Local lookup selector / HDMI color selector / HDMI state command | `104494E2 / 104D901C / 104DBF30` | `1044A3A2 / 104DC90C / 104DF820` |

All four scripts use the same hash-checked local inputs as the preceding
HDMI/card comparison and print the two builds separately. The display test
replaces an interrupt-mask service and controls the cache state. Digital
pixel conversion in the silicon and an N-Log recording on the card are
outside these measurements.

#### Firmware RGB uploads and measured model pixels

The independently mapped C1.70 and C1.62 upload helpers both write two
205-knot RGB banks per channel. When the measured ordinary and diagnostic
tables were substituted one bank at a time, the pinned qemu-expeed developer
used bank 0. Bank 1 alone changed register contents while both output planes
remained identical. All 32 luma and 10 of 16 chroma samples on the eight-patch
target changed with bank 0. These measurements cover the MIPU model output.
The card frame identity and the encoder read remain separate open questions.
[Source comparison, controls and reproducible pixel tap](experiments/mipu-tone-bank-pixels.md)

### Card movie baseline and N-Log research priorities

Two independently downloadable samples from [Optyczne's Z6 II recording test](https://www.optyczne.pl/42.5-Inne_testy-Nikon_Z6_II_-_test_trybu_filmowego_Podsumowanie_i_filmy_przyk%C5%82adowe.html)
supply an output baseline. The first 6 MiB of each MOV contained the movie
metadata and AVC parameter sets. Both prefixes contained the strings
`NIKON Z 6_2` and `Ver.01.01`. The firmware layout comparison uses C1.62 and C1.70.

| Published original | Video track (ffprobe) | AVC sequence header | SHA-256 of bytes 0–6291455 |
| --- | --- | --- | --- |
| [Film 4](https://pliki.optyczne.pl/NZ62/filmy_przykladowe/NZ62_-_film4.MOV), FX | 3840 × 2160, 25 fps, 120.36 Mb/s | High, level 5.1, 8-bit 4:2:0 | `5c2b1827320a2b691c5da0bb43b6a9505f678030661fb591fe819a8c3b312fd6` |
| [Film 7](https://pliki.optyczne.pl/NZ62/filmy_przykladowe/NZ62_-_film7.MOV), DX | 1920 × 1080, 25 fps, 12.38 Mb/s | High, level 4.1, 8-bit 4:2:0 | `c0acd5a7439fc3f4b94de67fbfa36e8f729bd235c37938dcbf220904d7756566` |

Bitrates are track averages reported by the container. Both tracks signal
full range and BT.709 primaries, transfer and matrix. On each prefix,
`ffmpeg -i prefix.mov -map 0:v:0 -c copy -frames:v 1 -bsf:v trace_headers -f null -`
independently exposes profile 100, chroma format 1 and both depth-minus-eight fields
set to zero. These observations establish stream syntax. Scene response, sensor
precision and actual range use would require pixel measurements.

**What the paid products provide.** Nikon's service adds an HDMI menu entry for
12-bit RAW output to a compatible external recorder. The recorder determines
whether the resulting file is ProRes RAW or Blackmagic RAW. Nikon documents
10-bit N-Log over HDMI separately. EOSHD advertises Z-LOG as a paid image
profile loaded from a memory card and lists Z6 II compatibility. The vendor
description establishes its advertised use. Its curve and its footage have
yet to be independently evaluated here.
[Nikon RAW guide](https://download.nikonimglib.com/archive4/ALaFi009bHw404g9Wx085U74N168/Z7IIZ6II_TG_RAW_%28Ru%2904.pdf) ·
[Nikon N-Log recording guide](https://nps.nikonimaging.com/technical_info/technical_solutions/z7_2_z6_2_tips/filming_n-log_footage/) ·
[EOSHD product description](https://www.eoshd.com/eoshd-z-log-nikon-z6-z7-d850/).

**Curve reference.** Nikon's forward transfer function gives nearest-integer
10-bit codes 127, 372, 603 and 619 for reflectances 0, 0.18, 0.90 and 1.00.
These are scene-referred reference values before any video-range rescaling.
The [comparison script](../scripts/check_nlog_tables.py) looks for exact full
tables in the hash-verified C1.70 master and slave images. It tests 256, 1024
and 4096 samples, linear input domains ending at 1 or 8, endpoint-inclusive
or endpoint-exclusive grids, nearest or floor rounding, and 16-bit
little-endian storage with output shifts 0 or 6. All 48 representations per
image returned zero complete matches. An unaligned positive control and a
one-word mutation check the search. Coefficients, interpolation, other grids,
vendor-specific packing and ISP-resident curves remain open.
[Nikon N-Log specification, section 2](https://download.nikonimglib.com/archive4/zMDhS00ZuoyY0502OFd16BeF1X67/N-Log_Specification_%28En%2901.pdf).

**Order of investigation**

1. Map each 4K frame-rate setting to a job and its enabled outputs. For the
   [two card writers](#precision-controls-before-card-output-15), identify
   the documented meaning of command field `+68[7:4]` or locate a software
   reference conversion with known inputs and outputs.
2. Follow the documented HDMI N-Log state to the ISP configuration that
   selects a curve or coefficients. Compare with the card path at the last
   shared processing stage. A candidate should match several reference
   exposures across both branches of Nikon's curve and have a justified input
   scale and output range.
3. Test whether the AVC input and output modes can both carry more than eight
   significant bits. An offline routing trace can establish a candidate.
   A convincing eventual recording would need a card file with 10-bit
   sequence headers and a controlled gradient/exposure series consistent
   with retained precision and the N-Log curve. An existing original
   C1.70 clip would already help validate the stock baseline.
4. Track the board identification independently using an attributable macro
   with board revision and a readable package marking. Board images address
   the power/recovery question. Recovery after interruption remains open.

## Service dispatcher and memory/configuration reads

Outer table `119F2784` includes `94FD/94FE/94FF`. Their first PTP parameter
selects a subcommand in `119F496C` (175 entries). These are not 175 advertised
GetDeviceInfo operations. General guard `104C966C` calls `1047C205`, which
reads RAM flag `C188BC40`. With the gate closed, examined F003/F032 requests
return `A004`. F001 is the exception used to enter service state.

| Path | Addresses | Meaning / limit |
| --- | --- | --- |
| F003/1 | Dispatch covered by PTP script | Returns a fixed padded model string, not a memory dump |
| F032 | Preflight `104B5386`, filter `104B5314`, executor `104B5488` | Address/length from PTP parameters 2/3; source passed to `1063F682` or copying path `104B53C6` |
| Dynamic region8 | Descriptor `C185EC88`, getter `103A6C64` | Boot-image address/length are zero; runtime descriptor is not established by that image |
| Video cache | `C188C060` | PTP property cache, not an image/encoder buffer |
| F02D | Preflight `104B4EC8`, executor `104B4F1A` | Copies region8 into a transfer buffer, masks bytes4/5, sends requested range |
| F030 | Executor `104B517A` → `104B48C6(8)` | Separate save/commit request; physical commit not emulated |

F032 has denied ranges including `10000000–13FFFFFF`, `C1000000–C17FFFFF`,
`C2B90000–C2B9105B`, `CC200000–CCAFFFFF`, and a dynamic region. The emulator's
synthetic descriptors do not authorize or predict reads of arbitrary hardware.

For F02D, the tested region size `0x1FFFC` is synthetic and agrees with the
examined backend/third-party report; it is not a current camera dump. Masking
uses original field offsets for IDs12/14 via `103C31E4`. The source region is
read-only in tests. The executor uses the shared USB buffer returned by
`1063F598`, not a fresh allocation per request; `1063F5AC` returns `0x1FFFF8`.

Two findings matter for any future client:

1. The preflight adds offset+length in 32 bits and accepts a tested overflow
   example. Only that preflight was exercised; its executor was not run.
   Client bounds must be checked without overflow.
2. Outer `2001` can contain nested `2007` for a transfer failure, or `A001`
   for an unavailable region. Check the nested result and actual data length.

The masked configuration result is not a full backup or a proven restore image.
No arbitrary memory-write or activation client is included here.

## Entry, exit and response-loss behavior

F001 handler `1047C278` calls `10505A4A(0)`, region preparation `104B6C10`,
`104939C6` (whose examined target `10376D0E` is a no-op), and transition
helper `1047C238(0)`. It sets `C188BC40=1` only if that helper succeeds.
All preparatory effects have not been exhausted.

F002 `1047C392` calls cleanup `1047C322`. While active, cleanup calls
`1047C238(1)` but ignores its result, clears `C188BC40/C188BC48`, and returns
success. Four injected lower-transition failures reproduce outer and nested
`2001` despite failure below. This is a confirmed weakness in success reporting,
not a claim that real cameras necessarily become stuck. Other cleanup routines
may contribute recovery and have not been fully traced.

PTP CloseSession `1003` reaches `1047C1BC → 1047B51E → 1047C322`, the same
cleanup. It is not an independent fallback. Additional cleanup callers around
`104665A4/10466640/10466666/1046667C` are not yet tied to physical USB removal.
Wait argument `0x7D0` is known, but its time unit has not been established.

### Master → EX message

```mermaid
flowchart LR
  F[F001/F002] --> T[1047C238 transition]
  T --> M[1038602E pending request]
  M --> S[10206E04 / serializer 10434FFE]
  S --> X[EX subsystem15 message9]
  X --> H[0802EC0C mode handler]
  H --> A[message10 status]
  A --> D[10435022 decode]
  D --> W[10385CAA worker]
  W --> C[Completion callback cleared]
```

Startup table `11990924`, row15 at `11990A14`, registers `102054FF` through
`10206CBA`. The path is `10206E04 → 102054FE → 10434E6C → 10434FFE → 10205698`.

| Mode | Eight-byte payload |
| --- | --- |
| Entry, mode0 | `09 00 00 00 00 00 00 00` |
| Exit, mode1 | `09 00 00 00 01 00 00 00` |

Internal queue channel1 becomes wire channel2. `102054EE/1020545C` supplies
subsystem15 and length8. Queue `ExCmdQuD` has vtable `C1887A78`;
`ExPrtTxE` worker `1020B7E8` reaches `10372B6C → 10372EEA → 1024321C`.
`1020BDB6` forms the packet, `1020BD96` participates in checksum calculation.
Transport retries/error counters do not establish rollback of a command.

### EX receiver

`08031D34` registers the 18-row table `2000D32C`. Row15 contains setter
`0802EC9D` and receiver `0802F96D`. Reply function is `08032000`.
Packet receiver `08031E70` validates header/channel/length and forwards
the eight-byte payload to `0802F96C`. Message9 stores the mode at `20014070`
and signals event `0x20`; worker `0802F484` calls `0802EC0C`.

The region table at `2000E79C` has nine 20-byte descriptors:

| ID | Flash source | Working RAM | Length | Refreshed on entry |
| --- | --- | --- | ---: | --- |
| 0 | `08004000` | `20038000` | 3628 | Parent range |
| 1 | `08004010` | `20038010` | 3608 | Yes |
| 2 | `08008000` | `20038E2C` | 4540 | Parent range |
| 3 | `08008010` | `20038E3C` | 240 | Yes |
| 4 | `08008100` | `20038F2C` | 512 | Yes |
| 5 | `08008300` | `2003912C` | 64 | Yes |
| 6 | `08008340` | `2003916C` | 3704 | Yes |
| 7 | `0800C000` | `20039FE8` | 24 | Parent range |
| 8 | `0800C010` | `20039FF8` | 4 | Yes |

Mode0 compares eligible slices and copies differing flash bytes into working
RAM, then `0802F43C` notifies only changed regions. Parent ranges overlap
their child slices; the tests check both direct copies and overlapping views.
The update image's calibration/default sectors are not a dump of the unit's
actual configuration. Mode1 skips this refresh/notification branch.

Both modes form `0A 00 00 00 00 00 00 00` (message10/status0). No persistent
service-state bit occurs in this specific handler. A separate command7 path
uses event `0x10 → 0802F57C → 08032120` to request saving. That distinction
does not rule out persistent effects inside unidentified peripheral devices.

`0802FB80` retries reply insertion while the queue returns `FFFF`, sleeping1
between attempts, without a local iteration limit. Queue acceptance is not
physical delivery. The handler does not roll back refreshed RAM if the reply
is lost. A repeated isolated EX entry leaves unchanged regions unnotified;
this is not proof that a PTP retry will reach EX.

### EX → master acknowledgment

`10434EB4 → 10435022` decodes wire message10 to internal code `0x12`,
normalizes status into `C188736A`, and routes through `10206CC4` to callback
`10385A94`. It stores status at `C18A7B7E` and signals event `0x80`.
Worker `10385CAA`, branch `10385DA4`, emits `03010003` for entry or
`03010004` for exit, calls `C18A7BA4`, then clears that pending callback.
Success is status zero.

Without a reply, `1038602E` rejects a new transition while that callback is
nonzero. A late valid response clears it and permits another low-level request.
This was emulated for both modes. Full PTP state and other cleanup are outside
that check. Initial master data sets the callback and service flag to zero;
`10385FC4` merely sets an interface pointer and is not pending-state cleanup.

## Peripheral side effects of entry

Callback table `2000D3C4` has six entries for regions6/5/1/4/3/1. No callback
is triggered if its region has not changed. Whole entry is therefore not
accurately described as a read-only operation.

### Region1: I²C register programming

`08024BB2 → 08029418` compares old `2001F737` with new region1+`0x117`.
A transition into5 calls builder `08028ED8` and programmer `0802B40C`;
out of5 uses `08028CF0` and `0802B234`. Writes use
`0802AE98 → 080449B0`, address `D6`, one-byte register addresses/data.
The corresponding 7-bit address is `6B`. The combined register fingerprint
strongly favors TI BQ25882, as detailed below; the address alone is insufficient.
There is also a GPIO-level operation through `0802B218`.

| Transition | Register order | Fixed bytes |
| --- | --- | --- |
| Into5 | `00,01,02,03,04,05,07,06` | `00=00`, `01=C0` |
| Out of5 | `06,00,01,02,03,04,05,07` | `00=A0`, `01=C0` |

Other fields are bitwise merges with the register shadow at `2001F59A`.
The out-of5 builder also preserves some descriptor fields. The exact
synthetic transactions are in [ex_peripherals.json](../work/analysis/ex_peripherals.json).
They must not be presented as captured camera calibration values.

`0802B014` writes and reads back registers00/01/03, with masks `FF/3F/1F`
and upper bounds `A0/18/19`. After three mismatches it writes `01=C0`.
In the tested path, transport success after this fallback can leave the
programmer's success status set despite mismatching readback. The test
models only read/write values, not the device's internal semantics.

Initializer `0802B170`, called at `08027256` and from error cleanup
`0802ACD4`, resets the ten-byte RAM shadow to
`00 80 A0 00 00 8D 33 00 CD 06`. It does not itself transmit those bytes.
`08024C70 → 080294B0` loads region1 with normalize=1; original callback
execution on that branch skips service-time peripheral programming.
These are software-initialization findings, not a complete boot proof.

### I²C0x6B identification: BQ25882 is the leading candidate

**Inferred identity, not a board-marking or live part-ID confirmation.** The
driver's register layout matches the TI BQ25882/BQ25883 charger family. A
variant-specific fault-bit test favors BQ25882. A shared driver or undocumented
compatible variant remains possible.

The following firmware evidence is independently reproducible from the EX hash
above. Field names are compared against TI's
[BQ25882 SLVSE40C](https://www.ti.com/lit/ds/symlink/bq25882.pdf)
([TI mirror](https://www.tij.co.jp/jp/lit/ds/symlink/bq25882.pdf)), §8.5:

| Firmware observation | Matching charger field |
| --- | --- |
| Register00, mask `FF`, bound `A0` | VREG[7:0] |
| Register01, mask `3F`, bound `18`; upper bits separately controlled | ICHG[5:0], EN_ILIM, EN_HIZ |
| Register03, mask `1F`, bound `19` | IINDPM[4:0] |
| Register04, two nibbles | IPRECHG / ITERM |
| Register06 bits 2/3 | BATLOWV / EN_CHG |
| Register07 bit 7 and low nibble | PFM_DIS / SYS_MIN |
| Read0B at `0802AD76`, result `&7` | CHRG_STAT |
| Read10 at `0802AE16`, result `>>7` | PG_FLAG (power-good event flag) |

The firmware limits are software policy, not necessarily chip maxima.
This is a multi-register match, reinforced by the driver living in task
`BatCmSvc` (`10010`, worker`08027E58`) and using object `BatCmFg3`.
Initialization runs through `08026620 → 080271F4 → 08027256 → 0802B170`.

The strongest discriminator is `0802AFA4` reading01 and `0802AFD4` reading11.
The tail `0802AFFA..0802B00C` tests bit7 of01, then bit3 of11 before storing
through its output pointer. Eight synthetic combinations execute these original
instructions, including adjacent-bit counterexamples. BQ25882 §8.5.18, printed
p54, calls REG11[3] `SYS_SHORT_FLAG`;
[BQ25883 SLUSDL3A](https://www.ti.com/lit/ds/symlink/bq25883.pdf), same section
and page, reserves it as zero. This favors BQ25882 without proving the exact
populated component.

The bounded driver search found five direct calls to read wrapper`0802AE48`:
registers0B/10/01/11 and dynamic readback. All six callers of readback helper
`0802B014` select00/01/03. No register25 read was found in that set; this does
not exclude every indirect path in EX. TI's REG25[6:3] identifies82 as`0010`
and83 as`0011` (§8.5.38, printed p67 in both reviewed revisions). No part-ID
read was sent to a camera.

**Board connections from static code:** index0 maps via`0804D998[0]=A0` to
descriptor`2000E45C`, I²C1 base`40005400`. Setup`08044ADC..08044B18` selects
PB8/PB9, AF4. GPIO resource40 maps to PE0 input;29 maps to PC9 output, set by
`0802B218`. Which charger pins these reach is unverified; naming them CE/PG
from functional resemblance would overstate the evidence.

The [board-photo comparison](BOARD_MAP.md) adds scale and surrounding-component
checks, plus an annotated viewer. It does **not** establish a physical BQ25882
location. In particular, PC9's observed polarity does not establish a direct
active-low CE connection, and PE0's three-state sample classifier does not
identify a charger pin. BQ25882 has no STAT pin. These are important limits on
using the firmware signals to label a photograph.

**Interpretation of the transition:** under the BQ25882 map, `01=C0` sets
EN_HIZ/EN_ILIM; it is not a nonvolatile-save or register-reset command.
`00=00/A0` corresponds to 6.80/8.40V limits, with charging separately gated.
These are register interpretations, not measured battery voltages.

Two additional cases execute the real RAM-shadow initializer before the
transition. Into5 produces `00:00 01:C0 02:A0 03:00 04:00 05:8D 07:80 06:33`.
The isolated out-of5 case produces
`06:33 00:A0 01:C0 02:A0 03:00 04:00 05:8D 07:00`. They start descriptor fields
at scatter-load defaults; the second is **not** an enter-then-exit session.
Other descriptor histories can change preserved fields. The earlier synthetic
shadow remains useful for testing bit preservation, but its bytes are not
camera defaults. Even the real initializer's shadow is a software policy:
for example its register00 shadow is00 while TI's reset value isA0.

### Charger power-on reset: documented condition, conditional board conclusion

TI documents register defaults after genuine POR, with internal bias supplied
from either BAT or VBUS. Thus loss of both sustaining supplies followed by
power restoration is the relevant condition. Disconnecting just one source
while the other sustains the IC does not establish POR. Watchdog expiry resets
selected fields; REG25's register-reset command is separate. See
[BQ25883 §8.3.1, §8.4.1 and §8.5.38](https://www.ti.com/lit/ds/symlink/bq25883.pdf);
the BQ25882 datasheet documents the same distinction.

The published experiments do not model power loss. For the leading candidate,
the inspected writes configure resettable control registers; there is no
EEPROM-program command in this sequence. Applying the datasheet conclusion to
Z6 II remains conditional on component identity and actual BAT/VBUS rail loss.
Camera OFF, cable removal and battery removal are user actions, not measurements
of those rails. No discharge time, complete-camera reset, or fault-recovery
guarantee has been established. Firmware may also reprogram the chip after POR.

### Region3: SPI2 commands and GPIO

`0802BBC0 → 0802E1B4 → event2 → 0802DB1C → 0802D824/0802DCE8`
validates and loads settings. `0802D7F4 → 0802DD0C` enqueues commands;
`0802D91C → 0802D8E4 → 08045894` transmits with DMA.

| Region offset, hex | Command byte | Data bytes | Accepted data range |
| --- | --- | ---: | --- |
| `20` | `04` | 1 | 0–4 or 8–12 |
| `24` | `0F` | 3 | Each byte 0–63 |
| `28` | `10` | 1 | 0–15 |
| `2C` | `1C` | 1 | 1–63 |
| `30` | `1D` | 3 | Each byte 0–63 |
| `34` | `1E` | 1 | 0–15 |

Command prefixes are checked too. Invalid input reaches diagnostic `0802146C`
and leaves the previous RAM entry. The update image's first `0x70` region3
bytes are zero and fail expected prefixes; those are not usable camera
calibrations. Initial table data includes `04→02`, `0F→000000`, `10→03`,
`1C→0D`, `1D→000000`, `1E→00`, before later initialization.

Resource `74 → descriptor2000E48C` gives SPI2 base `40003800`;
DMA resource `C6 → 2000D73C` gives `40026070`. `0802DC28` selects AF5
for PD3/PC3. PE8 is low for command and high for data; PA4 is low before
the command and high after data. PE14 is raised in `0802D554` and lowered
in shutdown `0802DE00`. D/C, chip-select and enable are behavioral
interpretations, not schematic net labels. Timer name `DspTpCy1` suggests
the top display, but the component identity remains unverified.

Subsystem descriptor `2000ED88` is exposed through registered getter
`0802DF94`. Init `0802DF9C → 0802E134` reobtains resources and clears
runtime pointers/counters. `0802E168` obtains region3, and `0802DA40`
clears 50 queue slots and rebuilds the full initialization sequence.
Worker event1 invokes setup `0802D554`. Shutdown clears the queue,
sends a closing command, lowers PE14 and disables/reconfigures GPIO/SPI/DMA.
No command7/EX flash commit was found in this inspected chain. External
NVM behavior cannot be excluded without the device's register specification.

### Region6: TIM2 period and deferred application

`08036730 → event40000 → 08036744 → 080361B6` prepares settings.
`080350CC` copies `0x42` bytes to `200175C4` and signals `0x80000` to
worker `08034DE0`, whose isolated branch `08035090` updates RAM.
Its shared tail can emit `03020001` when state3; later consumers are
not exhaustively traced.

The other branch, `08035FC0 → 0803C77C`, copies the same-size block to
`20018964`, signals `0x2000` on object `200188D8`, registered by `0803C030`
with worker `0803C5C5` (instruction address `0803C5C4`). For this isolated event:

- If `[2001887C+38] != 0`, set `[+44]=1` to defer application.
- Otherwise `0803C79C` copies settings to `20018922` and byte`+3A` to
  `20018718`. `08035400` writes **TIM2 ARR `4000002C`** and RAM cache
  `200187F4`.

The original integer arithmetic is
`ARR = floor(50,000,000 / floor(1,000,000 / rate)) - 1`.
Synthetic rate50 produces2499, rate60 produces2999. Neither input value nor
timer frequency was measured on hardware. The busy case performs no ARR write.

Timer identity comes from index2 via `08040370 → 0804DA90[2]=81`, registry
`08042360`, descriptor `2000E4FC=[81,2000F9C0,40000000,0]`, and
`080353C6` copying descriptor+8 to `200187E8`.
Initialization follows `080352E0 → 08036064 → 08035508 → 08035708 →
080353B4 → 080462CC → 080498F8`, rewriting CR1, PSC, ARR and EGR=1.
This is volatile MCU timer configuration with an explicit reinitialization
path, not a flash/EEPROM change in the examined branch.

### Remaining callbacks

Region4 reaches `080294F4(r1=0)`, updates RAM and copies `0x48` bytes via
`08024998`; its normalization branch is skipped. Region5 signals workers
`08030E34/08031A8C`; the isolated event copies word`200189C0→200189BC`.
The second region1 callback signals `0x80000` to `08036744`, whose
`0803616C` path reads offsets`11C/11E/392` and updates RAM flags.

## What power removal does and does not establish

| State | Established offline | Not established |
| --- | --- | --- |
| Master pending callback/service flag | Initial data initializes them to zero | All real reset paths execute that initialization successfully |
| EX RAM shadows/queues | Scatter-load and subsystem initializers rebuild/reset them | Real startup reaches all required states after a failed transaction |
| TIM2 ARR/PSC/control | MCU register state; explicit setup rewrites it | A particular user power action resets the intended physical domains |
| External I²C0xD6 | Exact sequences; BQ25882 favored by register/fault-bit match; TI documents POR for candidate family | Physical part identity, rail wiring and actual removal of sustaining power |
| External SPI2 target | Commands, control lines, startup/shutdown sequence | Chip identity, NVM effects, behavior of interrupted commands |
| Whole camera | No demonstrated persistent change in the inspected narrow paths | Guaranteed recovery by OFF/ON, unplugging USB, or battery removal |

[ST RM0402](https://www.st.com/resource/en/reference_manual/rm0402-stm32f412-advanced-armbased-32bit-mcus-stmicroelectronics.pdf)
distinguishes system, power and backup-domain resets; power reset excludes
the separately powered backup domain. This supports the need to distinguish
reset scopes, not a claim about Nikon's entire board.
[Nikon's manual](https://onlinemanual.nikonimglib.com/z7II_z6II/en/03_first_step_06.html)
documents an independent rechargeable clock battery. Its existence does not
prove it powers the inspected I²C/SPI devices. It does mean removing the main
battery is not proof that every supply inside the camera has disappeared.

The charger-family evidence narrows one uncertainty: its inspected settings
are resettable according to TI. The SPI target remains unidentified, and the
board's rail/reset routing remains unresolved. No assertion of guaranteed
whole-camera recovery follows.

## External reports and documentation

### External methods and integration decisions, 6 December 2026

The table identifies the
observation boundary for each finding. A host or external-camera result
has no Z6 II firmware run unless the linked card records a separate one.

| Question | Primary source and adopted control | C1.62 / C1.70 | What remains open |
| --- | --- | --- | --- |
| Who provides a ready descriptor, and what does a timer reply mean? | [Original instructions, addresses, queue and negative controls](experiments/frame-event-contract.md) | PASS / PASS. The getter refills the ready list from the source list. The AVC timer receives the same reply with or without a packet. | The identity of a normally completed image at source-list publication, and the ordering of its ownership release, reuse and callback. No event-to-exposure contract follows from the earlier address-only control. |
| Can an IRQ observer see unwritten planes? | [Pinned callback and actual guest IRQ/read trace](experiments/mipu-callback-order.md) | Model only. The line rises before writes; guest IRQ entry follows the callback. A new tick can write zero planes. | Other schedulers, silicon timing and native AVC pixel reads. |
| Is the shared gyro clock reliable across reconfiguration? | [Z30 backend, failed rate/flush and cold/installed controls](experiments/imu-sidecar.md#z30-shared-imu-rate) | Host Z30 model only. An early recorded timestamp shifts by 5 ms in both failure cases; only the frequency mismatch causes a retry. | A Z6 II sample stream tied to a known exposure, sensor axes and clock. |
| Are repeated exports independent captures? | [xioi v0.4.3 CLI and ZRV provenance manifest](experiments/zrv-export-manifest.md) | Host file-format test only. Two distinct equal-pixel payloads made four DNGs. The multi-group WAV has the expected declared duration and misplaced PCM. | Paired camera captures and independent audio timing. |
| Can the earlier fitter scores be compared? | [Common holdout, worst RGB rows and HS01 controls](experiments/host-tone-fit.md#common-score-and-optimization-controls) | RGB scores share the reference and units; parameterizations differ. Separate native table uploader PASS / PASS. | Hardware composition, producer of video parameters and recorded pixels. |
| Does Z7 II Open Gate transfer directly? | [v0.29.0 stage comparison and release evidence](experiments/open-gate-transfer.md) | PASS / PASS for stock resource and geometry controls. The original resource length differs from the Z7 II check. | A continuous Z6 II movie sensor-window packet, cadence through the encoder and measured coverage. |
| Does the Z7 IBIS survey supply gyro data? | [Author's per-body calibration and pending service report](experiments/open-gate-transfer.md#ibis-candidate-not-an-imu-stream) | Architecture candidate on both builds. | No Z6 II gyro sample or calibration attribution. |

**Recording acceptance.** A: existing checked configuration and geometry
remain reproducible in the nominated paths. B: the prepared-list refill and
ordinary/empty AVC service now have separate positive and negative controls
in both builds. C: the new QEMU guest reads a known develop from two synthetic
destinations. It does not identify a physical exposure at a native encoder
read. D: a camera-produced and independently decoded Z6 II movie was outside
scope. Test DNGs, WAVs and the ARM guest are host fixtures.

### External methods and integration decisions, 4 December 2026

The starting checkout was clean at `4f54d018166477a2d803b6f1be77c1e72dce776f`.
The [frontend audit](experiments/frontend-owner.md) and the [group-0x20
argument replay](experiments/mipu-avc-frame-identity.md#group20-resource-write) have different
observation points. Read each table column as a scope on that build.
Host controls are identified in the verification column.

| Finding | Source, revision and license | C1.70 | C1.62 | Adopted here | Verification | Remaining evidence |
| --- | --- | --- | --- | --- | --- | --- |
| RAW source changes across a copy | xioi, MIT, [raw12_video.h](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/z62_extensions/sdk/raw12_video.h), [RST analyzer](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/tools/analyze_zrv_source.py) | Stock prepared head and keyed lookup verified; 318 distinct decoded RAW frames across 323 timeline positions in xioi's reported clip | Same stock tests; physical capture unverified | Compare both frontend snapshots, sample agreement, per-stage return, queue occupancy and lost trace rows. Separate preparation and completion | [Five native epochs and synthetic RST controls](experiments/frontend-owner.md) | Producer of the ready list, actual completion phase, held generation and full pixels |
| PCM and post-stop storage benchmark | xioi, MIT, [rv_pcm_poll / rv_pcm_group](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/z62_extensions/sdk/raw12_video_pcm.h), [benchmark definition](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/artifacts/zrv13-write-bench/README.txt) | Author's branch targets this build | No matching audio taps established | Parse optional PCM counts and WBEN result/byte counts on the host | Synthetic PCM, WBEN, incomplete and missing trailer controls | Clip audio alignment, concurrent card throughput and p99 stalls on each configuration |
| Codec retention, intentional exposure repeats, movie queue commit | JKWTCN, MIT, [codec_notice / codec_released / repeat_retained](https://github.com/JKWTCN/z7ii-extensions/blob/86c6a37c66276f5320124d1f15f5c27ca2d56c49/plugins/movie_slow_shutter/movie_slow_shutter_frames.h), [sync_video_position](https://github.com/JKWTCN/z7ii-extensions/blob/86c6a37c66276f5320124d1f15f5c27ca2d56c49/plugins/movie_raw/movie_raw_mov_sync.h) | Two stock input banks, six Y/C pairs to encoder command in prior native trace | Same scoped trace | Retain matched Y **and** C, queue cursor advance, outstanding references, cached Y where mode permits. Treat cloned exposure and new presentation time separately | [Z6 II queue boundaries](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption) | Native last-use transition for a known generation and encoder plane reads |
| JPEG precapture and CFexpress loader | JKWTCN, same MIT revision, [precapture](https://github.com/JKWTCN/z7ii-extensions/blob/86c6a37c66276f5320124d1f15f5c27ca2d56c49/docs/jpeg-pre-capture.md), [host](https://github.com/JKWTCN/z7ii-extensions/blob/86c6a37c66276f5320124d1f15f5c27ca2d56c49/host/host.c) | Separate Z7 II features | Separate Z7 II features | Reuse the distinction between retained history and release. The loader selects a storage medium to load an extension | Source and changed-branch diff | Neither path identifies Z6 II RAW completion or card image consumption |
| IMU sample, clip binding and standalone journal | Wonder Lantern Z30, [PR 51](https://github.com/WonderLantern/wonder-lantern-z30/pull/51), [imu_setup / log_tick / log_poll](https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c), root MIT with third-party exclusions | Five original BVR/MOV references; clock and successful clip open unresolved | Five independently verified references; same limits | Versioned segmented journal, wrap, calibrated scale, bias and orientation, presentation anchors, finalization and loss checks | [Actual synthetic MOV, fresh-process export and static checks](experiments/imu-sidecar.md) | Real sample access/rates, clock/exposure correlation, IBIS/VR coexistence, and start/close/rename ownership |
| GCSV import and detector order | telemetry-parser, MIT or Apache-2.0, [0c14d5e detector order](https://github.com/AdrianEddy/telemetry-parser/commit/0c14d5e45c7514f08167375989d0814d0e7a2bd2), [GCSV reader](https://github.com/AdrianEddy/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/src/gyroflow/gcsv.rs) | Host format | Host format | GCSV 1.3, explicit Motion Data selection for a stock Nikon MOV; asynchronous acceleration retained separately | Pinned reader review, independent ffprobe PTS, CSV rows and scales | Playback/stabilization in a specific released Gyroflow application |
| Open Gate and continuous sensor area | Wonder Lantern Z30 [mode study](https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/docs/open-gate-32-readout.md), xioi pin above | Three normal card descriptor geometries verified | Same three geometries verified | Identify the active sensor window independently of downstream storage padding | [Native constructors](../scripts/analyze_frame_producer.py), project pins | Continuous full-height sensor timing and every downstream span over multiple unique frames |
| External NOR and sensor parameters | abaeyens, GPL-2.0-or-later, [Layout / ParamFlash](https://github.com/abaeyens/qemu-expeed/blob/b0d6d4a0deaead399b83982463216239a3530316/scripts/param_flash.py), [synthetic profile](https://github.com/abaeyens/qemu-expeed/blob/b0d6d4a0deaead399b83982463216239a3530316/scripts/synth_param_banks.py); nightglasses, [Z7 II NOR layout](https://github.com/nightglasses/z7ii-qemu/blob/baa8aa78e7d36dcec20c7c08b8c6b092840eafce/docs/inputs/nor/module.md), no root license identified for that document | Model reads table; verified firmware requests and conditional reverse arguments | Upstream fixed table guard rejects this master; local native routes pass | Independent loader, writer-argument and factory-byte provenance checks. External documentation used as a structural lead | [Load controls](experiments/mipu-avc-frame-identity.md#resource50-fill-controls) · [Local revision with reverse-route card](https://github.com/Findefor/Z6ModKit/blob/bdb2220e96b59558dd3f23e6cd6b02e40b70213a/docs/experiments/mipu-avc-frame-identity.md#group20-resource-write) | Real external sample/footer, backing origin before the write, physical transfer completion |
| Matrix/curves and Nikon development transform | Wonder Lantern [503a994 fitter](https://github.com/WonderLantern/wonder-lantern-z30/commit/503a9947f68260efa2514dff1ca42db2444e2c4f), file SPDX Community / root MIT discrepancy; [Nikon v2.00](https://downloadcenter.nikonimglib.com/en/download/sw/258.html), Nikon terms | Both stock RGB banks written, bank 0 changes model pixels | Same on this master | Standalone numerical fit, pinned original Z30 comparison, Nikon N-Log BT.2020 reference and disjoint validation grid | [Quantization, clipping, neutral and worst-case errors](experiments/host-tone-fit.md) · [Native bank A/B](experiments/mipu-tone-bank-pixels.md) | Physical bank selection/order, actual card-frame colors and full HDMI N-Log behavior |
| Classic Picture Control recipes | nextz5, MIT project with third-party notices, [NP3 generator](https://github.com/11ly322/nextz5-fw/blob/de65ac8ae630ccdf6d0d6ef1cf73d887d625bac2/tools/np3_gen.py), [release 1.6](https://github.com/11ly322/nextz5-fw/blob/de65ac8ae630ccdf6d0d6ef1cf73d887d625bac2/docs/RELEASE-1.6.md) | Host look targets only | Same | Contrast curve and global saturation can define test looks. Monochrome recipe also selects a different base | Generator source present; author reports curve/saturation retention, selective fields ignored by Z5 | Z5 runtime module's incremental C implementation absent at this pin. Z6 II photo, preview and video equivalence untested |

**Pinned revisions and branch drift.** On 4 December 2026, `git ls-remote
--symref` returned the pinned revisions above for Z30 `main`, QEMU `main`,
nightglasses `main`, nextz5 `main`, telemetry-parser `master`, and xioi
`port/z7ii-storage-diagnostics` (`master` was `f4a731b`). xioi's
`b1236066b2638f13796f4392cdf27c2c747c35aa..1b161125ebc66ec5cbcb8794e89c3878051abc1c`
adds the source-trace diagnostics, PCM and post-record benchmark. Source trace,
audio, ZRV13 and WRITE_BENCH have separate build gates. The 48 kHz PCM staging
path counts missing/partial groups. WBEN measures two sequential post-stop
32 MiB writes on the clip volume with 256 KiB and 2 MiB chunks and separate
cache-clean timing. The simultaneous-encoding workload is outside this benchmark. On Z7 II the
movie RAW PCM consumer stages blocks, matches the video timeline and writes a
track. These are candidates for an eventual A/V timing test. Here only the
host diagnostic PCM counters are implemented. The original captured waveform
and its video timing were unavailable. [Z7 II PCM polling and track writer](https://github.com/JKWTCN/z7ii-extensions/blob/86c6a37c66276f5320124d1f15f5c27ca2d56c49/plugins/movie_raw/movie_raw_pcm.h)

Z7 II `main` advanced to `03c670129733340ec24400d7bccae9f2ae64b18e`.
The diff against the supplied pin changes precapture's menu/worker handoff,
AF and other UI/release files; the movie_raw and movie_slow_shutter files
used here match their pinned versions. QEMU's
`bc78e22d329e7ed7973838c341f62a394dc5e1fc..b0d6d4a0deaead399b83982463216239a3530316`
changes documentation, packaging and documentation CI. Both the parameter
generator and MIPU calculations are unchanged in that diff. The Z30 IMU PR
merged on 3 December into `01556324`. The fitted photo source matches the file
at its introduction commit. The published Z7 II shutter WAV assets serve a
different purpose from captured PCM.

**Recording acceptance.** For level A (configuration) the established tests
compare only the nominated routes, formats, pitch, coefficients and error
branches. For level B (queues/ownership) the native per-job completion and
release, waits, queuing, empty-bank behavior and selected negative controls
passed in the fixture. The new descriptor test establishes one prepared-pool
transition. For level C (image to consumer), firmware register and descriptor
data are available through the encoder command; model pixels were observed at
the MIPU writer. No continuous native trace identifies a particular completed
exposure at an AVC pixel read. Level D requires a completed, independently
decoded physical MOV and was outside this task. The synthetic MOV in the
sidecar test checks host file handling. The earlier bank A/B restores baseline
Y/C in its ordinary control; the host integrations add no camera setting.

**Frame chain and substitutions.** The fixture supplies the initial frame,
resources/slot backing, mode and controller state, ready-list population,
lock model, device IRQ, timer and chosen completion/withholding. Distinct
original windows cover active record admission, a frame snapshot, preparation,
IIP completion/release, queue admission, batching and programming the codec.
The active-record producer does not establish a sensor exposure. In the case
that reaches the packet, job_input+0x738 receives a snapshot, gets cleared,
and is repopulated with the first pool-list slot. The frame pointer at +0x7E8
continues to identify a frame; the slot used by the packet can differ from
the snapshot. 0x42193081 is the frame request; 0x42193084 is a control
request. Six requests can reach codec programming with request six still
parked. Holding request three instead stops the fourth at an input-ownership
boundary. Boot orchestration, real copy completion, external resource bytes,
frame production cadence and codec pixel reads remain unverified.
[Native AVC cases](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption) · [Prepared owner](experiments/frontend-owner.md)

**Evidence tags.** The original-byte and source comparisons are `static`.
Stock code executed by the named emulators is `emulated`. The unique RAW
count, write stalls and Z30 physical IMU behavior are `hardware-reported`
by their respective authors. A causal explanation for individual missing
notifications is `inferred`; Open Gate, real IMU timing and end-to-end card
pixels remain `unverified`. An RST fixture or host numerical test does not
constitute a firmware run.

**Readout discriminator.** On both masters the three tested pooled selectors
give 1280×720, 1920×1080 and 3840×2160 active card descriptors, with pitch
1280/1920/3984 and storage heights 768/1088/2176. For UHD the stock setup yields a
slot capacity of 13,028,352 bytes under the supplied base and count of 18. Pixel padding
and pitch do not establish additional sensor rows. To advance Open Gate,
compare an original continuous movie setup against still/live-view and crop
controls. Follow its sensor-window dimensions and frame interval through RAW
pitch, buffer count/size, IIP/DMA, Y/C geometry and encoder descriptor over a
ring turn. Require distinct exposures at the target cadence and no span exceedance.
There is no established dependency on group 0x20.

The project's earlier Z6 II C1.70 QEMU pin drives two timing-generator
interrupt reasons from a virtual timer. It identifies stock ISR behavior,
while cadence in that model originates from the timer. The documented timing
model supplies no measurement of a continuous full-height sensor window.
[Z6 II TG model](https://github.com/Fly-beep-256/z62_qemu/blob/1a79b9dbdc7bef89f942baf0335b80cb6ba47e71/docs/tg-clock-model.md)

**Group 0x20 bounds.** The read and reverse-write tests use the stock modules
in separate windows. Phase 8 asks for NOR [0x13E80000,0x13F4A100);
full resource asks for [0x13E80000,0x13FE8000), each into RAM. Both include
0x13F4A0F0..F1. Conversely, after an assumed preparation success, the worker
asks for 0x168000 bytes from model RAM 0xC7F00000 to NOR 0x13E80000.
That range includes the sample and excludes the footer. The separate four-byte
footer call to 0x13FFFFFC..FFFF takes ENDM from the executing master's
initialized RAM, C1.62 0xC185E160 or C1.70 0xC185E5D4. Both argument
windows stop before the backend. The phase-8 sample lies only 16 bytes
before the exclusive end of the read; the footer is a different check. All five modules were rechecked by size,
SHA-256 and CRC in each original package. The model's generated sensor profile
is not a physical read. With C1.70, `Layout.from_image`, then both an empty
`ParamFlash(layout).images()` and `synth_param_banks.flash(layout).images()`
give `00 00` at the sample and `45 4E 44 4D` at the footer of the
0x180000-byte bank. C1.62 fails the source's fixed C1.70 holder-table guard.
This is a provenance control on the simulator. The installed footer and sample
remain unknown on **both** builds. [Per-build arguments and footer source](https://github.com/Findefor/Z6ModKit/blob/bdb2220e96b59558dd3f23e6cd6b02e40b70213a/docs/experiments/mipu-avc-frame-identity.md#group20-footer-source)

### Spare boards and repair photographs

Checked 2026-11-12. Photos can establish a populated part only when both the
camera/board attribution and the marking are readable. A seller's compatibility
title alone is weaker evidence. No published photo reviewed here confirms the
charger marking or its BAT/VBUS wiring.

| Source | Observed evidence and limits |
| --- | --- |
| [Z6 II mainboard listing](https://www.ebay.com/itm/318114192387), [side A](https://i.ebayimg.com/images/g/TAwAAeSwvlZp0-6~/s-l1600.webp), [side B](https://i.ebayimg.com/images/g/TtUAAeSwPHhp0-7A/s-l1600.webp) | Both sides at 1200×1600; Nikon EI-223 and STM32F412 markings are visible, with USB-C/HDMI connectors. No readable BQ25882/83 marking. Attribution is the seller's, not a documented extraction from a camera. A possible silk sequence `2136 14-01 A7` is not established as a service part number. |
| [Additional Z6 II mainboard, ended listing](https://www.ebay.com/itm/287100787170), [SD side](https://i.ebayimg.com/images/g/hsgAAeSw2zNo9fJx/s-l1600.webp), [USB-C side](https://i.ebayimg.com/images/g/t5cAAeSwdDVo9fJw/s-l1600.webp) | Additional unobstructed views, 1600×1147 and 1600×1024. The board occupies most of the image width. Inspected the USB-C-side small ICs at native resolution using an unenhanced crop; no reliable BQ25882/83 transcription. A request for the USB-C image as `s-l9600.jpg` returned an 80×80 placeholder, not a higher-resolution original. |
| [AliExpress 1005010161490916](https://aliexpress.ru/item/1005010161490916.html), [international card](https://www.aliexpress.com/item/1005010161490916.html) | User-supplied source, reviewed 2026-11-12. The international page's `imagePathList` supplied five unsuffixed JPEG originals: all decoded as **800×800**. Two SD-side views and three USB-side views, including an additional straight-on USB photograph. Watermark: Camera Parts Global Store; cover labels Z6 II. No readable BQ25882 marking; P1/P2 remain unresolved. Native URLs, hashes and rectangles are in the [board viewer](board-map.html); see [comparison details](BOARD_MAP.md#aliexpress-gallery-originals). |
| [Z6 II/Z7 II DC board, deda-6067](https://www.ebay.com/itm/394657347050), [component side](https://i.ebayimg.com/images/g/RSwAAOSwtUFkebIS/s-l1600.jpg), [contact side](https://i.ebayimg.com/images/g/OpkAAOSwfRBkebIV/s-l1600.webp) | Both actual images are 1000×1000 despite the URL size. The board occupies roughly 400 pixels, with a HAGEZA watermark and a label covering components on the contact side. Useful layout views, insufficient for the charger marking. The photos themselves are labeled Z6 II / DC PCB; compatibility remains seller-attributed. |
| [Alibaba Z6 II motherboard](https://www.alibaba.com/product-detail/New-Original-for-Z6-II-Motherboard_1600237296306.html), [CDN original](https://s.alicdn.com/@sc04/kf/H2b5d045066ea4b58b336f86af63ea91cf.jpg) | 1000×1000 view of the SD side. Additional seller-attributed source; no readable BQ25882/83 marking. |
| [Uquid Z6 II mainboard](https://uquid.com/shop/product/new-repair-parts-main-board-motherboard-for-nikon-z6-ii-z-6ii-igyDTZQWGWWfY), [AliCDN original](https://ae01.alicdn.com/kf/H6cefe56617da401db1bc85f103df8e60s.jpg) | 1082×1080 view of the SD side. The original image host is AliCDN; another storefront is not automatically an independent board photograph. No charger identification from this image. |
| [Sunsky Z6 II motherboard](https://www.sunsky-online.com/de/p/EDA005697801/For-Nikon-Z6-II-Original-Camera-Motherboard.htm), [CDN image](https://img.myipadbox.com/upload/store/product_l/EDA005697801.jpg), [Fruugo mirror](https://www.fruugo.co.za/compatible-camera-motherboard/p-354593494-903281650) | 750×750 SD-side image; no readable charger marking. Model attribution comes from the indexed title and matching reseller SKU, since the direct product page returned 403. EDA005697801 is a shop SKU, not a Nikon PCB number. Requested gallery/original variants returned 403; the smaller catalog version was 150×150. |
| [Z6 II/Z7 II power-board listing](https://shopee.ph/Original-Z6-II-Power-Board-Z7II-Powerboard-Repair-Replacement-Parts-For-Nikon-Z6ii-Z7ii-Camera-i.751331072.19500323775), [image](https://down-ph.img.susercontent.com/file/7898912ce642c03220ffe7a4597e806a) | The board occupies only a small portion of the 800×800 image. IC markings and rail labels cannot be read reliably; model compatibility is seller-claimed. |
| [Photo-parts Nikon component catalog](https://photo-parts.com.ua/parts/dbphp.php?part=nikon), [Z6 II photo folder](https://www.photo-parts.com.ua/parts/imgbrowse.php?folder=IMG_STORE/Nikon%20Z6%20mark%20II%20PCB) | The model-specific text row includes BD9867, CQ0, MAX77711B and STM32F412. These are database claims, not verified markings; the model's photo folder reported no uploaded photos. |
| [RepairMan listing titled Z6II power board](https://repairmanstore.com/products/z6ii-power-board-z7ii-powerboard-z6-mark-ii-z7-mark-ii-power-board-camera-repair-accessories-for-nikon-z62-z72-z6-ii-z7-ii), [conflicting image](https://cdn.shopify.com/s/files/1/0795/3114/7478/files/Sca334b31b29d46dfa834ff274e9e150a4.webp?v=1785318662) | Image explicitly says “For Nikon D500”. Excluded as Z6 II component evidence despite the listing title. |

The expanded marketplace pass inspected source images, rather than treating
search-result image descriptions as observations. Those descriptions can invent
ports or misidentify a board. CDN size suffixes likewise do not prove native
resolution. No generative sharpening, reconstructed lettering, or photograph
was used to promote the BQ25882 inference to confirmed identity.

Further source boundaries: [Photo-parts' Z6 II category](https://www.photo-parts.com.ua/shop/Nikon_Z6_2)
also lists a mainboard explicitly described as first-generation Z6, P/N 12U4U;
the category does not establish that it is a Z6 II board. The checked
[Spares2Repair Z6II page](https://spares2repair.co.uk/search-results?aid=2765983&model=Nikon_Z6II)
contains accessories, not a useful mainboard photograph. Some eBay catalog and
store searches failed or no longer exposed the items indexed by search engines;
such snippets were not treated as inspected photos. No seller was contacted.
The [AliExpress 1005012838351134 lead](https://www.aliexpress.com/item/1005012838351134.html)
was indexed as Z6II/Z62, but neither its inaccessible product page nor the checked
Pricearchive pages yielded another usable original. No additional useful original
was obtained from the Taobao/1688/Lazada searches. This is a bounded search result,
not a claim that sharper photos do not exist.

Repair-video leads, **frames not inspected in this review**:

- [DIGI SERVICE: Z6II defective LCD cable repair](https://www.youtube.com/watch?v=P4SrwxqTUu8),
  2022-09-04; public page retrieval timed out.
- [Samamg: Z6 II water-damage disassembly/repair](https://www.bilibili.com/video/BV1694y1c7Xv/),
  2023-12-21; page retrieval returned HTTP412.

These links are a research index, not evidence of markings inside those videos.
For future photos, the candidates have different packages: BQ25882 is 25-ball
DSBGA about 2.1×2.1 mm, BQ25883 is 24-pin QFN 4×4 mm
([TI comparison, §5](https://www.ti.com/lit/ds/symlink/bq25883.pdf)). Size alone
is insufficient. Useful contributions are existing sharp photos of both sides,
model/board revision, component location and a readable marking. No new camera
disassembly or live measurement was performed for this report.

### Service and firmware references

- [Nikon Z6 II download center](https://downloadcenter.nikonimglib.com/en/products/556/Z_6II.html)
  provides user and RAW/N-Log technical guides, not the needed service-recovery
  procedure. Z6 II/Z7 II were absent from the checked
  [Self Service Repair catalog](https://ssr.downloadcenter.nikonimglib.com/en_US/1/product_data.xml).
  This does not claim internal Nikon documentation does not exist.
- [NikonUnlock PR1](https://github.com/summershrimp/NikonUnlock/pull/1),
  head `68e07f1640f796b72c40edee2ac52310d260fc8f`, reports a normal service
  cycle on one Z6 II C1.70 using native macOS access. Ordinary OFF/ON with
  USB attached is not a battery-removal or fault-recovery test. External
  HDMI RAW activation is not internal N-Log10-bit support. Upstream activation
  scripts were reviewed, not executed here.
- [Z6 II QEMU](https://github.com/Fly-beep-256/z62_qemu/tree/1a79b9dbdc7bef89f942baf0335b80cb6ba47e71)
  models MCU-local AIRCR reset and explicitly leaves real reset routing/full
  physical cold boot unconfirmed. Its modeled waiting interface is a hypothesis.
  A documented diagnostic command is not proof of a complete recovery path.
- Related NikonHacker/repair/photography discussions did not yield a reproducible
  Z6 II C1.70 fault-recovery demonstration in this review. Old DSLR RAM hacks
  and first-generation Z6 anecdotes are not transferred as evidence.

The slave module's ExMcu/Adjustment strings were traced to a diagnostic
package dictionary (`10870CEC→C1014C98`, getter`1005E894`, printer`100563C6`).
They did not identify the executable recipient; the actual message9 receiver
was found in EX. This is a useful negative result for future searches.

## Most useful contributions

1. Confirm the BQ25882 inference at I²C0x6B using attributable Z6 II board
   markings or existing part-ID evidence; identify the SPI2 target. Share clear
   repair/spare-board photographs with board revision and component location.
2. Trace reset/rail dependencies and exact power-on defaults, including
   whether any inspected external commands can modify NVM.
3. Complete outer F001/F002 preparation/cleanup and asynchronous consumer
   tracing; distinguish local flags from a successful physical transition.
4. Trace internal10-bit encoder capability and ISP routing independently
   from HDMI property values and RAW activation.
5. Reproduce or challenge the narrow emulator cases with explicit assumptions.

Use the repository's Issues/Discussions and [contribution guide](../CONTRIBUTING.md).
Provide hashes, even instruction addresses, relevant snippets, stub boundaries,
and counterevidence. Do not attach firmware binaries, keys, serial-bearing dumps
or unredacted device traces.
