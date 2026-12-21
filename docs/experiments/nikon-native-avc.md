<a id="nikon-native-avc"></a>
# Every sync through the guest MOV writer

Can the stock guest close a decodable file when the modeled AVC device
loads its six rotating inputs on **every** picture, rather than emitting
one I_PCM IDR and 14 P_SKIP? If so, each picture sync must have its own
RAM read, a matching IDR in the FAT file and an exact NV12 decode.
The [host diagnostic](nikon-frame-avc.md) did not test this route.

## Inputs and boundary

Use the [same ARM/Thumb masters and extraction](mipu-avc-frame-identity.md#inputs-and-method),
runtime base 0x10020000 (subtract only for module code offsets). Base
a40ff8f005f1ed1bac493c546fb8045dd40acdce plus this change. Compare the
[monitored input control](nikon-avc-inputs.md) with separate cold
48 s guests: modeled marked FE, FHD 30000/1001, saved HDMI 10-bit request,
Off, lever 20, HPD 22, REC 35/38. Same start manifests, build, observation
sites and controls; no substituted W1, new breakpoint, lower OPEN,
patched master or host movie writer. Virtual card and peripherals only.
**Hardware NO-GO.**

Patch Arne Baeyens' qemu-expeed main
[663416a2, expeed6_h264_encode_frame](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L190-L316)
(GPL-2.0-or-later), not guest code. At the existing DI tap, inside the
sync callback, pass the same contiguous NV12 buffer (1920×1080, 8-bit)
directly to a synchronous Linux FFmpeg/libx264 child via pipes. QP 0,
one thread, veryfast, keyint 1. On odd syncs encode the same picture
twice and retain **only** its second IDR to alternate idr_pic_id 0/1.
No previous or future picture is available to the encoder. This is
a host codec **in the model's data path**, not EXPEED compression.
Return the VCL before the existing bank, ring, receipt and IRQ code.
Keep the model AUD and send SPS/PPS only at the guest's programmed
GOP-15 boundaries. No readback of dumped inputs to supply the guest.

## Decode alone missed the first failure

**C1.70 negative control PASS for reproducing a framing FAIL.**
Sending SPS/PPS on every sync yielded START, STOP and close, 81/81
correct NV12 decodes, 80 displayed, but **75 malformed samples**.
On non-GOP heads, the second MOV length covered SPS, Annex B prefix,
PPS, Annex B prefix and IDR together. Checking only the decoded pixels
would have accepted it. The strict check instead requires exactly
length-prefixed AUD + the matching IDR. The negative replay requires
the specific defect, using the file's own parameter sets. Its 79
W1 matches, two blanks, 81 coded and −8/5 PCM delta belong only to
that separate guest.

## Paired observations

**C1.70 primary PASS; C1.62 decisive regression PASS** for complete
publication and pixel identity. **Supported** for these diagnostic
guests, **refuted** for universal W1 freshness. Both stock controls
give 81 coded, 80 presented, only six distinct decoded pictures,
27 receipts and a strict clock **FAIL** by −8/5 stereo frames.
Same-build comparisons use only the common ordinal prefix.

| Guest | Sync = IDR = decoded | Shown | Distinct | ACK | Target wrote / retained / blank | Latest W1 | Reversals | PCM frames / delta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C1.70 | 78 | 77 | 73 | 26 | 68 / 4 / 6 | 22 | 22 | 124920 / -24/5 |
| C1.62 | 78 | 77 | 70 | 26 | 66 / 3 / 9 | 22 | 19 | 124920 / -24/5 |

All IDRs alternate pic_id 0/1. The **guest** still indexes only 1,
16, 31, 46, 61, 76 in stss; it does not flag every IDR as seekable.
The first sample remains edit-hidden. Strict PCM clock **FAIL** in
both diagnostics. Neither guest lost a coded tail: the terminal sync
came after 78 pictures, not after the controls' 81. This is not a
fixed-timing codec replacement. Of 156 pictures, 141 matched a measured
W1, but only 44 matched the most recent one; 15 were unbound blanks.

- C1.70: 72 W1 matches; unbound zero samples
  3, 19, 23, 27, 74, 75; maximum bound age 3942.705 ms. Of 78 common
  ordinals, 43 sync times, 64 selected RAM images and 4 decoded images
  agree with control; first changed input at 31. Video payload
  4,843,623 bytes, peak sample 256,350 bytes.

- C1.62: 69 W1 matches; unbound zero samples
  11, 14, 38, 40, 55, 59, 62, 63, 74; maximum bound age 3675.838 ms. Of 78 common
  ordinals, 26 sync times, 55 selected RAM images and 4 decoded images
  agree with control; first changed input at 28. Video payload
  8,294,690 bytes, peak sample 468,122 bytes.

Guest MOV SHA-256 (private captures):

- C1.70 diagnostic: `71b8283db609a4db52c61f9f62672136aebcd1cae10f56de205298369716c741`
- C1.62 diagnostic: `4d768000fec760c52804ad3c7964f4945062827a62138e4f9b1171d49f541cd4`
- C1.70 negative: `58d98a8c8e0ec13f315325954a868f2a6af03c0a4187816246041c5685fccef2`

Check the cold request, admission, START, STOP, FS close, switch, moov,
join, successful close and extraction against both FAT copies. Rebuild
queue packets, bank leases/ACKs and timed W1 overlaps in **that guest**.
Join TP sync → DI position and both plane hashes → VF VCL hash → MOV
sample offset and contents → FFmpeg NV12 hash including the hidden
first sample. Independently check avcC, SPS vs entry, edit visibility,
sample/chunk tables, ffprobe PTS/DTS, stss, stereo PCM duration and full mdat
coverage. Keep the controls' original I_PCM/P_SKIP validator intact.

### Acceptance correction: composition timestamps

The PTS/DTS check in 511daca verified **ffprobe's interpretation**, not
a complete stored composition clock. On the same five files, the
[composition parser](../../scripts/check_nikon_mov_presentation.py)
found version-0 CTTS rows `(0, 3003), (1, 0)` repeated once per triple.
The first row assigns nothing; the second assigns one zero offset.
Coverage is a contiguous prefix, not every third picture.

| Original MOVs rechecked | Explicit zero offsets | Unassigned suffix |
|---|---:|---:|
| Both diagnostic builds | 26/78 each | 52 each |
| Both stock controls and C1.70 malformed control | 27/81 each | 54 each |

**C1.70 PASS; C1.62 PASS** for reproducing partial CTTS. As in the
[stock presentation audit](nikon-presentation.md), unassigned offsets
are unknown, not stored zeros. Linear PTS and the shown counts above
are consistent with ffprobe extending zeros through the suffix. Neither
the PTS check nor exact decode proves that order is specified in full.
No new boot. The three paired reports retained all previous fields;
the checker now also reports both CTTS summaries. Missing CTTS, altered
zero-count rows, shifted coverage and a nonzero assigned offset fail.

A W1 match is not proof of current RAW or an exposure. Retained means
the most recent target failed and the earlier matching bytes persisted.
A blank is the unmodified all-zero RAM pair without an observed W1.
Current means the latest observed W1 globally; reversals compare
adjacent bound W1 transactions only. The host workload and encoded
sizes are different. Do not identify cross-guest samples by ordinal
alone or infer real-time throughput, general decoder compatibility,
physical bit depth, or a complete sync index from successful closure.

## Reproduce offline

Use the [#83 relink environment](nikon-avc-inputs.md) and original
same-build after_wide controls. Linux arm64 QEMU 9.1.0, image SHA-256
`9139f87c8734f72d697bbc37503d32ddb73496a4680dd0bb58f8533a491747ce`,
FFmpeg 6.1.1-3ubuntu5 / libx264.so.164; replay with FFmpeg 6.0.
Run with no network, read-only /opt and separate empty private outputs.
Mount scripts at /tools and patches at both /patch and /owner.
From /opt/qemu-9.1.0/build run
`python3 /tools/relink_nikon_native_avc.py`; for the C1.70 negative
only add `--repeat-headers`. Two independent relinks matched for each:

- diagnostic: `fdc1ffb3b3324336dd777b536ea13c486b7a767a853ac54699200dea48993597`
- repeated headers: `bae22402e3bcfe433f8beb79e6dd07e23917d18dc2d8629ca4e73b51b5bdb315`

Mount each resulting ELF as /monitor and use a new /out per guest;
master at /master, pinned upstream scripts at /vendor/scripts. Save
combined output as the sibling .log of the host capture directory.

```sh
QEMU=/monitor LAB_LANE="$lane" LAB_ROWS=1 LAB_ROW_PC=1 LAB_OWNER=1 \
  LAB_INPUTS=1 LAB_BARS=1 LAB_BYTES=1 LAB_FIXTURE=1 LAB_W1=1 \
  PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
  python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer state --schedule after_wide --end-at 48

"$py" scripts/check_nikon_native_avc.py "$capture" --master "$master" --control "$stock"
"$py" scripts/check_nikon_native_avc.py "$negative170" --master "$master170" \
  --control "$stock170" --repeat-headers
"$py" -m unittest discover -s tests -p test_nikon_native_avc.py
```

Use 170 / C1.70 or 162 / C1.62 for lane / build. Keep all captures,
movies and reports private. Next: isolate which guest buffer/IRQ timing
change first alters the number of completed triples, separately from
the six-position selection's missing or older W1.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-native-avc",
  "label": "Every-sync diagnostic AVC delivered synchronously to the stock MOV writer",
  "anchor": "nikon-native-avc",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": [
    "scripts/check_nikon_native_avc.py", "scripts/relink_nikon_native_avc.py",
    "scripts/check_nikon_avc_inputs.py", "scripts/relink_nikon_inputs.py",
    "scripts/check_nikon_late_rec.py", "scripts/check_nikon_lineage.py",
    "scripts/check_nikon_fidelity.py", "scripts/check_nikon_w8_transition.py",
    "scripts/check_nikon_mov_presentation.py", "scripts/w8_recorded_mov.py", "scripts/nikon_codec.py", "scripts/run_nikon_ddc.py"
  ],
  "conditions": "FHD30 after_wide cold guest, #83 control, synchronous lossless x264 callback, no host mux. Repeated headers negative C1.70 only.",
  "limits": "Synthetic 8-bit model, differing trajectories, unchanged GOP-15 index, old and blank inputs, partial CTTS (ffprobe zero extension only), strict PCM failure; no hardware claim.",
  "nodes": [
    {"id":"claim.nikon-native-avc-payload","label":"Every diagnostic picture reached the closed guest MOV as an exact IDR and decoded to its own RAM observation.","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-native-avc-ctts","label":"Only 26/78 diagnostic and 27/81 stock or malformed samples per file have explicit CTTS offsets. Linear PTS beyond that prefix are ffprobe interpretation.","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-native-avc-prefix","label":"Successful full decode suffices to validate the C1.70 writer's sample framing with repeated parameter sets.","builds":["C1.70"],"hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-native-avc-order","label":"Every-sync diagnostic encoding alone restores current W1 on every coded picture.","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges": [
    ["exp.nikon-native-avc","depends_on","exp.nikon-avc-inputs"],
    ["exp.nikon-native-avc","depends_on","exp.nikon-frame-avc"],
    ["claim.nikon-native-avc-ctts","depends_on","claim.nikon-stock-ctts"],
    ["claim.nikon-native-avc-payload","depends_on","claim.nikon-input-positions"],
    ["claim.nikon-native-avc-order","depends_on","claim.nikon-native-avc-payload"]
  ]
}
```
