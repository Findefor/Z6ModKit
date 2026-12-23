<a id="nikon-reverse-hpd"></a>
# Assert modeled HDMI HPD after recording has started

**C1.70 primary PASS; C1.62 decisive regression PASS.** All three saved
requests (Off, N-Log, HLG) start and close in this order; they start on
the **effective Off** path. In the override arms the observed snapshot
and restricting REC cache update only after STOP and file closure.
Every measured developer job uses the Off RGB windows and 2,016-byte
pitch; none of the attributed AVC inputs is N-Log or HLG. This is not
simultaneous live override recording. Hardware NO-GO.

## Question and prediction

The [early HPD control](nikon-live-color.md#nikon-live-color) asserts HPD
before REC and shows a cached denial for N-Log/HLG. The [pre-roll
experiment](nikon-preroll.md#stock-transition-inside-the-diagnostic-guest)
removed HPD before admitted START, with a saved diagnostic feed. Reverse
that order without substituting pixels: start on low HPD with the saved
override, then assert once during REC. A switch during recording should
appear in the snapshot/cache or in live developer register windows; a
real encoder-input switch also needs matching loaded Y/C bytes with
source attribution. The ordinary Off and separate HLG arms distinguish
an N-Log-only effect from a general late override refresh. A C1.70 N-Log
STOP moved from 38 to 42 s tests whether elapsed time since the plug is
sufficient: if so, the refresh near 38.8 s should still occur during
the longer recording. This is a timing discriminator, not a proof of
the instruction that waits for STOP.

## Setup and evidence

Base `2e71a16` plus this change. Original little-endian ARM/Thumb masters
at runtime base `0x10020000`; subtract only to obtain code file offsets.
Per-build SHA-256 below. The [read-only relink](../../scripts/relink_nikon_reverse.py)
builds on the [W1 series and owner observations](nikon-owner.md#provenance-and-boundaries)
in Baeyens' `qemu-expeed` 663416a2. Move the model's single late HPD
edge from **22 to 36 s**, without a preceding plug/unplug. Extend the
existing dump horizons to FE600/develop603, retaining the developer-4
lower bound. No guest patch or new native breakpoint. The Linux arm64
QEMU 9.1.0 ELF SHA-256 is
`3741ac2807346777682f74db4d944a81f9111dbbdf58a6caed11ee7b2d12ebe9`.
Fresh defaults boot, then a recording boot per arm, FHD30, saved HDMI
10-bit request, modeled card and marked Bayer scene, lever at 20 s,
REC at 35 s and STOP at 38 or 42 s, end at 48 virtual s. Compare scene,
card, default and EX input hashes within build; the saved requests
change flash. The two N-Log timings match **all** initial hashes.

Join the paired REC down/up windows, native precondition and same-cache
read/result, request/admission and successful START. Verify the original
EDID waits and base/CTA readback to a single `[1,18]` handler after
START. The pre-START scalar is 1, same destination as admission, cache
`1:0`, snapshot `1,0,0`; the observed STOP key has no second condition
query. Compare ordered commits to that same cache, same source and mode
0, no inhibit. At the first override snapshot, gate words become
`110` (N-Log) or `101` (HLG), but the cache pair is still `1:0`. The
next commit restricts it to `0:512` or `0:1024`; the typed record closes
normally **before** either transition. Ordinary Off remains `1:0`.
CPU0 logged conversion words are exclusively ordinary `84888c` before
STOP; after STOP the selected override is observed as `808080` or
`828284`. Those conversion logs are not applied MIPU jobs.

| Build / saved request | START | HPD handler | STOP entry | First close after join | New snapshot / effective cached pair |
| --- | ---: | ---: | ---: | ---: | --- |
| C1.70 Off | 35.935623664 | 36.498164400 | 38.000864488 | 38.551240520 | 38.771835048 / `1:0` unchanged |
| C1.70 N-Log | 35.945290912 | 36.506552000 | 38.000939384 | 38.563101976 | 38.778209824 / 38.828418608 `0:512` |
| C1.70 HLG | 35.944902512 | 36.498567328 | 38.000968296 | 38.562722544 | 38.780137504 / 38.814233400 `0:1024` |
| C1.70 N-Log long | 35.945290912 | 36.506552000 | 42.001649720 | 42.565115648 | 42.816370856 / 42.822974512 `0:512` |
| C1.62 Off | 35.944075800 | 36.506845016 | 38.000927312 | 38.561845800 | 38.779690632 / `1:0` unchanged |
| C1.62 N-Log | 35.944307232 | 36.507768224 | 38.000981760 | 38.561421592 | 38.780832360 / 38.831336608 `0:512` |
| C1.62 HLG | 35.944184472 | 36.440342296 | 38.000929672 | 38.561661752 | 38.778661144 / 38.804406848 `0:1024` |

Times are virtual seconds. Closing is verified after the ending codec
sync (`fs_close → switch → moov → join → joined(0) → close(0)`) with
live FAT allocation read from both copies. At long STOP the START,
handler and first four IDR load observations match the short N-Log
arm. The same 36.506552000 s handler is followed by 165 developer jobs
before STOP, versus 45 in the short arm. The long cache changes near
42.823 s, after the entire short-STOP transition window. A fixed delay
from the plug alone is refuted in these two arms; STOP and closure
move together, so this does not distinguish the effect of STOP from
later worker or reconfiguration completion. Another REC after cache
refresh was not attempted.

## Measured output and unresolved inputs

All **666** observed developer jobs (78 per short arm, 198 long) have
complete hash-matched register dumps. All six padded RGB windows match
the build's ordinary ROM; `2016` pitch alone is not the discriminator.
No developer job is observed after the new post-close snapshot in
these logs. Of 612 W1 writes, 605 have independent full-plane dumps
matching the archived Y and C digests and W1 taps. Each first W1
(developer 3) is a log-only observation outside the existing dump
selector; do not manufacture a file or count it as dump-verified.
`matched_scope` binds the marked source and current complete W8 store
in the bounded ledger; no separate FE/MIPU sensor replay was performed
here. Pair matches without that source scope do not inherit the latest
job's profile. The C1.62 N-Log W1 series includes one partial/different
reader, not used as a scoped AVC input.

Join each native modeled I_PCM load to the actual programmed slot, to
the last preceding overlapping W1 (if one exists), and to both plane
hashes in the FAT IDR. Verify the emitted VCL hash, exact untrimmed and
edit-aware FFmpeg decode and the P_SKIP references; do not count a
P_SKIP as a new input. The original guest controls recording and file
publication; the modeled codec emits simplified I_PCM/P_SKIP, not
physical Nikon compression. Every short file has 60/60 coded and 59
edit-visible samples, 96,096 stereo PCM frames. The long file has
180/180 coded and 179 edit-visible samples, 288,288 PCM frames. All
have exact coded duration (PCM16 stereo at 48 kHz), successful host
quit and partial CTTS. This is not a full stored PTS clock or a
source-scene A/V synchronization witness. Separately, all 540 diagnostic
RAM taps and their dumps match the active slot and recorded hash. The
36 actual IDR loads match both planes of their diagnostic tap; the
other taps do not prove actual new pixel consumption.

| Arm | Observed W1 / matched source scope | AVC IDR load → scoped FE (one-based MOV samples 1, 16, …) |
| --- | --- | --- |
| C1.70 Off | 69 / 59 | 14, W1 unscoped, 36, 59 |
| C1.70 N-Log | 73 / 60 | 14, W1 unscoped, 36, 59 |
| C1.70 HLG | 71 / 58 | 14, blank without W1, 36, 59 |
| C1.70 N-Log long | 180 / 134 | 14, W1 unscoped, 36, 59, 74, W1 unscoped, 96, 119, W1 unscoped, W1 unscoped, 164, 179 |
| C1.62 Off | 74 / 61 | 14, W1 unscoped, 36, 59 |
| C1.62 N-Log | 72 / 48 | 14, 29, 44, 59 |
| C1.62 HLG | 73 / 61 | 14, W1 unscoped, 36, 59 |

**27/36** IDRs are attributed to observed Off W1. Eight have exact
W1/load/decoded planes but no contemporaneous complete W8 store for that
develop event; their origin remains unscoped. The one C1.70 HLG sample
16 has **both all-zero input planes**, decoded into the FAT sample,
and no preceding overlapping observed W1. It is not a borrowed frame,
an HLG transformation or proof no other observer could ever find a
writer. The different C1.62 N-Log attribution at sample 31 shows why
one must not copy same-ordinal plane lineage between runs.

## Reproduction and limits

Use the [read-only relink environment](nikon-preroll.md#private-reproduction)
and the [existing capture flags](nikon-live-color.md#private-reproduction)
with the reverse ELF, `LAB_ROWS=1 LAB_ROW_PC=1 LAB_OWNER=1 LAB_INPUTS=1
LAB_BARS=1 LAB_BYTES=1 LAB_FIXTURE=1 LAB_W1=1`. For a private reproduction
relink with `python3 /tools/relink_nikon_reverse.py`; use
`python3 /tools/run_nikon_reverse.py capture "$build" /master /vendor
/out/replay --arm late --observer rec --depth 10 --tone "$tone"
--schedule "$schedule" --end-at 48` in each independent empty output.
`after_wide` supplies 35/38 and `reverse_long` supplies 35/42; the
pinned reverse ELF determines HPD timing in either. Existing archived
inputs can be checked without building or running QEMU. Python 3.9.6,
FFmpeg 6.0 and FFprobe 4.4 on macOS arm64:

```sh
"$py" scripts/check_nikon_reverse.py "$data/rev170off" "$data/rev170nlog" "$data/rev170hlg" \
  --long-nlog "$data/hold170nlog"
"$py" scripts/check_nikon_reverse.py "$data/rev162off" "$data/rev162nlog" "$data/rev162hlg"
"$py" -m unittest discover -s tests -p test_nikon_reverse.py
```

Trace SHA-256 prefixes: C1.70 Off `557ddaf3b3d43824`, N-Log
`44fd747022b63c03`, HLG `312f8d1c6867210a`, N-Log long
`83e38b118db44db8`; C1.62 Off `79193b683c579868`, N-Log
`e60c8af66a7bc30b`, HLG `1d5d19732d7076bd`. The script reports full
log, media and per-input plane hashes without exposing archived paths.
Changing the last post-STOP commit destination or removing the STOP
release is rejected in all six short logs. Unit controls separately
reject premature or missing cache transitions, different cache/source
parties, one changed plane, partial overlap, wrong order and a long
control with mismatched initial flash or borrowed first IDR.

Next witness: trace the first native reconfiguration wake/consumer after
closure and independently observe a second START decision, without
inferring live N-Log, advertised precision or silicon behavior from
these emulated conditions.

<details>
<summary>Evidence graph · START before modeled HPD</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-reverse-hpd",
  "label":"HPD asserted after effective Off recording starts: override refresh after closure",
  "anchor":"nikon-reverse-hpd",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_reverse.py","scripts/relink_nikon_reverse.py","scripts/run_nikon_reverse.py","scripts/check_nikon_live_color.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_rec.py","scripts/check_nikon_avc_inputs.py","scripts/w8_recorded_mov.py"],
  "conditions":"Cold 1080/29.97 guests, modeled HPD asserts only at 36 s after START from REC at 35 s. Off/N-Log/HLG STOP 38 s on both builds; independent C1.70 N-Log STOP 42 s.",
  "limits":"Archived modeled codec and guest writer; no observation after the override snapshot in MIPU, no second REC decision, eight unscoped W1 loads, one blank without W1, no physical color or timing inference.",
  "nodes":[
    {"id":"claim.nikon-reverse-hpd-start","label":"With HPD delayed until after START, each saved tone arm starts effectively Off and closes before the override snapshot and matching REC cache refresh.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-reverse-hpd-timer","label":"A fixed elapsed time since plug alone makes the N-Log cache switch during the longer recording.","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-reverse-hpd-planes","label":"All observed MIPU jobs match ordinary Off ROM windows and all 27 scoped AVC loads bind to Off W1; nine loads do not prove source color.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-reverse-hpd-next","label":"Which completion wake permits the post-close reconfiguration, and what would another REC decide after that cache update?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-reverse-hpd-start","depends_on","claim.nikon-rec-mask"],
    ["claim.nikon-reverse-hpd-timer","depends_on","claim.nikon-reverse-hpd-start"],
    ["claim.nikon-reverse-hpd-planes","depends_on","claim.nikon-live-color-raw"],
    ["question.nikon-reverse-hpd-next","depends_on","claim.nikon-reverse-hpd-timer"],
    ["question.nikon-reverse-hpd-next","depends_on","claim.nikon-preroll-transition"]
  ]
}
```
</details>
