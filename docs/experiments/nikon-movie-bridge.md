<a id="nikon-movie-bridge"></a>
# First diagnostic N-Log W1 movie: measured source, separate Off writer

**C1.70 PASS, C1.62 PASS** for pixel provenance and complete diagnostic
publication, **not** stock N-Log recording. Strict PCM clock **FAIL**.
Hardware NO-GO. The firmware never took an N-Log W1 into its recording
queue here. The only bridge between these **two** cold record guests
is an explicit read-only model input, not a shared clock or shared RAM.

## What changes at REC?

Base 6bc36cd. Same [stock masters, addresses and sensor limitations](nikon-live-color.md#nikon-live-color)
(runtime base 0x10020000; subtract only for module file offsets), same
FHD30, STANDARD request, HDMI 10-bit, synthetic marked scene and blank
virtual card. Run with Off, N-Log and HLG separately. Repeat **both**
C1.70 N-Log source and writer from cold. If denial shuts down N-Log
processing, no later W1 should match its own new RAW and ROM. If the
writer uses its local Off surfaces, those digests should match the decode.

The source observer reproduces the corresponding #96 jobs, stores,
W1, reads and NAL records exactly through 36 s. For every FE43–123
(inclusive, before marker wrap), check the pair of original CPU0
conversion records, the six padded RGB windows against the embedded
master, and the SHA-256 of the entire active register file. CPU0 words
are 84888C / 808080 / 828284 respectively. Regenerate RAW12 from each
logged FE shape, exposure, gains and scene marker; replay the pinned
MIPU with that register file and compare both full output planes. No
replacement tone tables. This is model color, not calibrated Nikon
exposure. In particular C1.62 still uses a model factor of 1.0.

| Source | scoped W1 before / across / after condition return | no W1 | W1 without current store | enqueues / NALs by 36 s |
|---|---:|---:|---:|---:|
| C1.70 N-Log (also repeat) | 41 / 1 / 23 | 8 | 8 | 0 / 0 |
| C1.70 HLG | 40 / 1 / 24 | 4 | 12 | 0 / 0 |
| C1.70 Off | 40 / 1 / 21 | 3 | 16 | 18 / 9 |
| C1.62 N-Log | 40 / 1 / 15 | 5 | 20 | 0 / 0 |
| C1.62 HLG | 29 / 1 / 16 | 10 | 25 | 0 / 0 |
| C1.62 Off | 41 / 1 / 21 | 6 | 12 | 18 / 8 |

Before means W1 complete; after means FE begins after the result.
N-Log and HLG have identical RAW on **81/81** ticks per build but
different W1 on **63/63** and **43/43** jointly scoped ticks. Off
has **0/81** identical RAW per build: an admission control, not an
isolated tone-table experiment. The repeat agrees on 81 RAW and 65
scoped W1. Each take is between consecutive FE jobs, bound to its
actual job-9 publication, row, selected W8 and W1 destination by
[the row ledger](nikon-w8-families.md). In these two N-Log intervals
all 8 and 5 missing W1 have unaligned DRAM-class W8 words. In contrast
the 8 and 20 unmatched writes have eligible W8 addresses but no
corresponding current store. Neither class supplies a new proven pixel.
No extrapolation of the Off allocator trace to these guests.

A confirmed generation also requires the full 1,695 × 2,014-byte
current MIPU stores at pitch 3024, current-only last writers in the
sealed journal for 5,343,106 pixel bytes, W3 evaluation and 0x2D
cache reuse, both captured W1 planes and eight matching marker taps.
164,696 outside bytes are not credited as pixels. This measures the
modeled callbacks, not all DMA or physical 12-bit transport.

The observed common REC checks through precheck succeed. The
**cached return** differs: 0:512 (N-Log), 0:1024 (HLG), 1:0 (Off).
The overrides return zero with no intent, upper request, enqueue,
programming, sync or AVC read. Off reaches command, intent, request,
admit, accepted. FE108 is written between enqueues one and two. The
third enqueue holds the first read pair. Times below are guest ns,
not joined across boots.

| Off | W1 FE108 | enqueue 3 | program Y / C | first load |
|---|---:|---:|---:|---:|
| C1.70 | 35442836576 | 35482082632 | 35684272592 / 35684272712 | 35717620840 |
| C1.62 | 35452106016 | 35491805496 | 35724770096 / 35724770216 | 35758130840 |

## The model-only bridge

For slot i, take FE43+i if verified, else hold the last verified
generation. Never fill backwards, never substitute the writer's
newest W1. Missing first source or incomplete interval is fatal.
The private index is the source log SHA-256 followed by 81 developer
IDs. Mount it and the selected source surfaces read-only. In a **new**
Off guest with stock START 35 / STOP 38, the [#95 callback](nikon-native-avc.md)
still samples its local RAM (DI), but actually encodes the selected
W1 (BR) synchronously using its existing lossless 8-bit NV12 input.
The original writer closes the file on the emulated FAT card.
No lower OPEN, ROM edits, host mux, LUT, color correction or file repair.

Check the owner ledger and the ordered DI → BR → IDR triple on every
sync, including SHA-256 of the plan, selected input bytes and VCL.
Require all 81 emissions and samples, exact FAT extraction, complete
mdat accounting and all 81 full decoded NV12 hashes, not just the
80 edit-visible pictures. No decoded frame equals its concurrent local
DI in **any** of the five writer boots.

| Input → Off writer | distinct / held | MOV bytes | MOV SHA-256 |
|---|---:|---:|---|
| C1.70 N-Log, both runs | 65 / 16 | 1449243 | ce01f6e9004a3bb904a6f31b9f501e194f32e3a0fab5a507b5984fa0d92f58e8 |
| C1.70 HLG | 65 / 16 | 1440389 | 9797499f528233c150b17b50772f4810076861c2b5b41d6791c515845040478b |
| C1.70 Off | 62 / 19 | 1285475 | 0f4ee208f6d430dbd31b4d664e041d8f5ba7fdcc311952cdcaa14bd1772772b0 |
| C1.62 N-Log | 56 / 25 | 1505997 | 6275f7335179ea6e27c10d7785255c075c06c075603dde3e676939a62bce1931 |

C1.70 N-Log holds (1-based): 3, 11, 15, 19, 23, 27, 31, 35, 39,
43, 47, 55, 59, 67, 71, 79. The repeated MOVs are byte-identical.
All five: 1920×1080, 30000/1001, 4:2:0 **8-bit**, six sync index
entries despite all-intra coding. CTTS assigns 27/81; linear PTS
beyond that prefix are ffprobe interpretation. 129728 PCM frames
at 48 kHz, −8/5 frames vs the coded video, **not** a clock fix.
Audio is the writer guest's, not the source scene's.

## Private reproduction

Use the [#95 offline mounts and environment](nikon-native-avc.md#reproduce-offline),
the pinned 663416a2 tree and [#96 controls](nikon-live-color.md#private-reproduction).
In the build directory relink each variant to a fresh private /out.
Mount the appropriate resulting ELF as /monitor for each capture.
Keep the #95 LAB_* flags, QEMU=/monitor and PYTHONUNBUFFERED=1;
separate /out and sibling .log for each. Here ref is the unmodified
same-build, same-tone #96 capture; model is the pinned qemu/ source.
Keep the feed on the source filesystem. Everything generated is private.

```sh
# Source build, then guest
python3 /tools/relink_nikon_w1_series.py
python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --tone "$tone" --schedule live_color --end-at 36
# Host, absent feed directory
"$py" scripts/check_nikon_w1_series.py "$source" "$ref" --tone "$tone" --model "$model" --feed "$feed"
# Writer build, then guest with additional mount "$feed:/feed:ro"
python3 /tools/relink_nikon_movie_bridge.py
python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer state --tone off --schedule after_wide --end-at 48
# Host, reprove every source tick and verify the actual writer and decoder
"$py" scripts/check_nikon_movie_bridge.py "$source" "$ref" "$writer" \
  --tone "$tone" --model "$model" --master "$master"
"$py" -m unittest discover -s tests -p test_nikon_movie_bridge.py
```

Both relinkers pin ELF digests. Test controls reject a missing first
frame, a future selection, wrong row, marker, plan, generation, reader,
clock, packet, or a joint three-picture truncation. The verifier reports
the source tick separately from the selected generation. Next: can
one guest preserve measured N-Log surfaces across an admitted transition?

<details>
<summary>Evidence graph · live W1 series and separate writer</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-movie-bridge",
  "label":"Proven N-Log W1 source and separate diagnostic Off guest movie",
  "anchor":"nikon-movie-bridge",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w1_series.py","scripts/relink_nikon_w1_series.py","scripts/check_nikon_movie_bridge.py","scripts/relink_nikon_movie_bridge.py","scripts/check_nikon_live_color.py","scripts/check_nikon_w8_families.py","scripts/check_nikon_native_avc.py","scripts/check_nikon_lineage.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_ddc.py"],
  "conditions":"Separate model guests joined by an explicit read-only W1 plan. FHD30, HPD22, FE43-123, REC35, Off writer STOP38. Both source triplets; primary repeat and control movies.",
  "limits":"No admission under N-Log. Immutable measured pre-recorded surfaces, explicit holds, synthetic exposure, 8-bit callback, partial CTTS, PCM clock failure. No hardware inference.",
  "nodes":[
    {"id":"claim.nikon-movie-refresh","label":"New scoped N-Log W1 continue across the denied condition without a native recording queue; the first Off read binds to FE108.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-movie-all-fresh","label":"Every N-Log tick in FE43-123 supplies a confirmed current W1.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-movie-bridge","label":"The diagnostic model encodes measured N-Log W1 in a separate Off writer, matching all 81 decoded pictures per file, including explicit holds.","evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["claim.nikon-movie-refresh","depends_on","claim.nikon-live-color-raw"],
    ["claim.nikon-movie-refresh","depends_on","claim.nikon-live-color-load"],
    ["claim.nikon-movie-all-fresh","depends_on","claim.nikon-movie-refresh"],
    ["exp.nikon-movie-bridge","depends_on","exp.nikon-w8-families"],
    ["claim.nikon-movie-bridge","depends_on","claim.nikon-movie-refresh"],
    ["claim.nikon-movie-bridge","depends_on","claim.nikon-native-avc-payload"]
  ]
}
```
</details>
