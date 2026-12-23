<a id="nikon-active"></a>
# Single active developer: where fresh pictures are lost

**C1.70 / C1.62: experiment PASS, color alone FAIL.** Hardware NO-GO.
Unlike the [parallel developer](nikon-live-recording.md), this instrumented
model has no second development call, recording queue, stored picture list
or external pixel input. Current synthetic RAW12 enters the active MIPU.
The guest still authorizes **Off**, not internal N-Log. This separates
the color problem from two independent address-selection problems.

## Profile and first picture

Use the same [cold controls](nikon-live-recording.md#private-reproduction):
HPD up at 22 s, denied REC at 35, down at 36, second request at 39,
STOP at 41.96 / 49.968. Check both masters at load base 0x10020000
(no new firmware offsets), DDC, original handlers, cache and snapshot,
actual acceptance, STOP, closure, FAT, exit and independent timer witnesses.
No guest code, register writes or eligibility decisions are patched.

For **each** stream develop, compare all six native RGB windows with
the build's ROM. Re-decode every 0x6000-byte register dump and match
the model's measured 3,384-byte field span from matrix_src up to, but
not including, decompand_src. The model retains the FE55 configuration:
only this span is applied to active 2016-pitch jobs; no frame, address,
exposure or geometry is copied into the recording job. Hashes before and
after must agree with the selected arm through the last post-STOP job.
The first Off job has no measured full stream store. Times are virtual;
the long 8-bit route runs show:

| Build | Native N-Log, pitch 3024 | First Off, pitch 2016 | Acceptance | Last Off |
|---|---|---|---|---|
| C1.70 | FE1–132, through 36.225833 s | FE133, 39.829615 s | 39.914516 s | FE450 |
| C1.62 | FE1–137, through 36.392599 s | FE138, 39.828601 s | 39.914586 s | FE455 |

The first picture works **without either address intervention** in
the color arm: C1.70 FE146/develop150, C1.62 FE151/develop155.
W8 Y EF5A6A00 → W3's shared 2D evaluation → actual W1
8E01F800/8E21F600 → programmed AVC slot 0. Whole W1 SHA-256 prefixes
661c396faad544 and 5380379d62daf5 respectively. At sample 2 the
programmed pair instead retrieves FE136 / FE141. Reading valid pixels
and getting a new VCL is not sufficient.

## Discriminating arms

* **off**: no hold or address changes; first native Off pixels and
  fully bound post-START Off outputs must disagree with FE55 processing
  of the same RAW. This held for all 51 / 47 in-scope frame reads
  (including repeated sources) on C1.70 / C1.62. **color** holds the measured parameters alone.
* **w8** also resolves an IIP source outside **both** completed
  same-generation W8 stores to the first store. Never write into a
  zero, unaligned or otherwise foreign source chosen by the guest.
* **route** additionally reads the latest completed W1 Y and C from
  guest memory at sync, even if the addresses differ from those
  programmed for the bank. This is a diagnostic selector, not evidence
  of a corrected firmware descriptor. No time shift or new frame clock.

| Arm, 60 coded | Current | Older in scope | Foreign W8 | Before START | Distinct decoded |
|---|---:|---:|---:|---:|---:|
| C1.70 color | 13 | 30 | 14 | 3 | 58 |
| C1.62 color | 10 | 37 | 12 | 1 | 59 |
| C1.70 w8 | 15 | 45 | 0 | 0 | 60 |
| C1.62 w8 | 17 | 43 | 0 | 0 | 60 |

Thus even 60 distinct pictures can be **out of order**. These are
exclusive categories with pre-START tested first. Foreign input is
not credited as verified color. The route arm yields:

| Build | Current, unique, decoded | FE | W8 changes | AVC pair changes | W3 cache / direct W1 |
|---|---:|---|---:|---:|---:|
| C1.70 | 60/60 | 146–205 | 12 | 45 | 60 / 0 |
| C1.70 | 300/300 | 146–445 | 93 | 215 | 300 / 0 |
| C1.62 | 60/60 | 151–210 | 17 | 43 | 59 / 1 |
| C1.62 | 300/300 | 151–450 | 130 | 203 | 298 / 2 |

## Proof and falsifiers

An acceptance control changed paired RP and RS-set values (0x2344
or 0x2360) while preserving the original take in both 60-picture route
logs. Timer, frame and coverage checks alone still passed. Require
each take to equal the last preceding native MMIO words, including
takes outside the selected span. Both mutations now fail per build.

Join these original RS takes, two completed stores, their pitch/height,
the resolved IIP row, actual consumer, W1 full-plane writes and the
last unoverwritten Y/C pair at the actual encoder read. Exclude
overlap with every observed non-W1 output on both actual planes,
not just the programmed pair (the older PX-read check cannot see
these new AC reads). Require
5,343,106 current pixel byte reads (including repeated accesses),
164,696 other bytes with the W3 cache or 164,256 when W1 evaluates
2D directly, with the respective consumer split. Match both plane
hashes and the complete 3,110,400-byte read; join programmed bank,
queue, ACK, synchronous diagnostic IDR, native MOV sample and independent
lossless decode including picture 1. Compare every credited FE by
rendering its measured synthetic input on the host. The separately
pinned #100 command tape is **analysis-only**, matched to this boot's
own full FE55 calibration. It is not a guest mount or pixel source.
C1.70 reference/active exposures are 2.095/16.765, C1.62 1/1;
color retention does not calibrate scene exposure.

Reject holes in FE or develop, wrong rows, partial reads, duplicate
RAW or W1, invalid sync deadlines and noncausal use. Distinguish:
(1) newest complete W1 at sync and newest FE at IIP; (2) newest RAW
at sync. Both hops individually take less than 33.370 ms and all three
streams advance by 33,370,000 or 33,356,944 ns. The initial 34 ms
age limit rejected C1.62. The legacy `single_period` report checks a
**fixed** age limit of 33,370,000 ns, not the actual RAW interval.
The [validator order checks](nikon-active-validator-order.md) report
the measured next RAW interval and whether a newer RAW has appeared
at sync separately. All three checks agree on these route runs:
C1.70 **PASS** 32.609–32.622 ms, C1.62 **FAIL on every sample**
34.501–34.514 ms, one newer FE already present. No dropped generation
in the selected span. The two-boundary result is not a freshness pass.

First sync follows acceptance by 381.531 / 382.339 ms. Ten initial
FE ticks per build are not selected; 9 / 8 selected FEs in the long
runs are after STOP during drain. Exact coded PCM count 96,096 /
480,480 (60 / 300), not proof of scene sync. The edit presents
59 / 299 pictures and CTTS covers 20 / 100. Host exit, MOV clock
and frame age are separate results; route hosts and coded clocks PASS.
Next: remove the read-address override without dropping the actual W1.

## Reproduce privately

Use the pinned Linux build and environment from the cold controls
above. Keep the master read-only and networking disabled. No /feed.
Active ELF SHA-256: `69449dded294a3300e7ce05b559814b765ab0e1f53ad1a74f9d85df21e629433`.
Use a fresh output directory and sibling combined log per run.
Set LAB_ACTIVE on the container before launch. The runner restricts
the mode and uses the same keys/barrier as run_nikon_live.py.

```sh
python3 /tools/relink_nikon_active.py
# mode off, color, w8 or route; preroll_early 48 or live300 56 (route)
LAB_ACTIVE="$mode" python3 /tools/run_nikon_active.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --tone nlog --schedule "$schedule" --end-at "$end"
# Host only: model = pinned upstream qemu directory, iip = linked hw/arm.
python3 scripts/check_nikon_active.py "$capture" --mode "$mode" --model "$model" \
  --iip "$iip" --tape "$same_build_verified_live300/live-route.bin"
```

<details>
<summary>Evidence graph · Active MIPU and measured W8 and W1 in the recording loop</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-active",
  "label": "Active MIPU and measured W8 and W1 in the recording loop",
  "anchor": "nikon-active",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_active.py","scripts/relink_nikon_active.py","scripts/run_nikon_active.py","scripts/check_nikon_live.py","scripts/check_nikon_preroll.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_avc_inputs.py"],
  "conditions": "Synthetic FHD30; late HDMI N-Log to accepted Off; a single active MIPU and actual DMA; control, W8 repair, W8 plus encoder selection.",
  "limits": "Two-boundary continuity, not latest RAW on C1.62. Color and selection interventions, software AVC, no native N-Log admission or hardware result.",
  "nodes": [
    {"id":"claim.nikon-active-color","label":"Holding measured N-Log parameters alone delivers a consecutive sequence on the programmed stream.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-route","label":"Resolving foreign W8 sources and reading the newest completed W1 yields 60 and 300 exact unique post-START frames through the guest writer.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-active-age","label":"All active frames arrive before a newer RAW exists at AVC sync.","builds":["C1.62"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-active-pair","label":"Can AVC read only the original programmed pair without the latest-W1 override?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-active-color","depends_on","claim.nikon-live-calibration"],
    ["claim.nikon-active-route","depends_on","claim.nikon-live-verifier-clock"],
    ["claim.nikon-active-route","depends_on","claim.nikon-source-phase-w8"],
    ["claim.nikon-active-route","supports","question.nikon-live-native"],
    ["claim.nikon-active-age","depends_on","claim.nikon-active-route"],
    ["question.nikon-active-pair","depends_on","claim.nikon-active-route"]
  ]
}
```
</details>
