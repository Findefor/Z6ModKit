# Cold movie request, real FAT allocation and the first closed file

16 December 2026 · Z6 II · C1.70 primary, C1.62 confirmation ·
[Public observations](avc-w8-full-movie.json) · [Decision](../STATUS.md)

<a id="full-start"></a>
## Question and prediction

Can the guest itself accept a recording request after normal slot and
mode handling, submit to an active encoder, stop and leave a readable
file? A mounted but almost full card should separate successful attach
from usable space. If the missing key 4 and the storage rejection in
[#35](avc-stop-pending.md#avc-w8-media-admission) share a necessary
storage cause, a lever transition without a card cannot set key 4.
A closed container alone must not count as a fresh image sequence.

<a id="full-fixture"></a>
## Inputs and method

Base [#37](avc-w8-slot-routes.md) `9c5077700eda72aa032a02d5a11efa2055fedf40`.
Original EG masters, ARM little-endian, runtime addresses, load base
`10020000`. [Provenance and hashes](mipu-avc-frame-identity.md#inputs-and-method).
The [runner](../../scripts/run_w8_full_movie.py) checks the build, upstream
Python inputs, settings layout, boot landmarks and byte identity of the
master at **file offset** `20000` in the private simulated flash.
Nothing here targets a connected device.

* Reuse [qemu-expeed main at 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975)
  (GPL-2.0-or-later): `expeed6_install_xqd`, the board's PCIe/MSI and
  QEMU NVMe, including the pin's MSI and power-state compatibility
  changes. No new NVMe, SD slave or host file-service substitute.
  `make_sd_image.build` makes **XQD's** disposable 1 GiB MBR/FAT32
  backend, first partition LBA 8192; no shared sectors across cases.
* The board models boot, timers, peripherals and Ex MCU reports.
  `drive_poweron.main` uses its **existing volatile GDB startup call**
  (device state event 3 at virtual second 10). This is not a trace from
  physical reset. No later guest call, START result, readiness flag,
  queue injection, lower OPEN, storage return or close is supplied.
  The added probes read registers/memory only. `plain` omits all added
  probes, not the upstream power-on. Virtual time uses icount shift 3.
* One sacrificial cold guest supplies the stock default store at 20 s.
  Each case boots a **new machine** with that build's initialized
  synthetic banks plus the 16 launcher settings, not keys 3, 4,
  `168C` or `1B0C`. No resumed RAM, concatenated runs or device data.
  C1.62 uses separate idle, device object, settings and bank tables;
  C1.70-specific board constants (including `FW_SENSOR_PARAMS_VA`)
  preclude a C1.62 exposure or image-fidelity claim.
* Synthetic 6064×4040 NKSCENE1, upstream FE, IIP and H.264 models,
  not a Nikon hardware codec. No project IIP patches in this run.
  Reported reentrant XDMA blocks and timer clamping remain model
  limitations. A changed schedule can change the payload. At 20/23/26 s
  an exploratory instrumented C1.70 run had valid mode and slot but no
  request; do not infer general liveness or a physical timing threshold.

### Reproduce

Public Python checks (no firmware, QEMU, video, or FFmpeg needed):

```sh
"$py" scripts/check_w8_full_movie.py
"$py" -m unittest discover -s tests -p 'test_w8_*movie.py'
"$py" -m unittest discover -s tests -p test_w8_recorded_mov.py
```

Private replay: Linux arm64 Ubuntu 24.04, Python 3.12 with NumPy,
gdb-multiarch, binutils-arm-none-eabi, dosfstools and mtools.
Use the exact pin above and [QEMU 9.1.0](https://download.qemu.org/qemu-9.1.0.tar.xz)
(SHA-256 `816b7022a8ba7c2ac30e2e0cf973e826f6bcc8505339603212c5ede8e94d7834`).
In an isolated build with GLib, JPEG, pixman, fdt, zlib, Meson, Ninja,
Python venv, a C/C++ toolchain and patch, run the pin's
`bash "$vendor/qemu/apply_and_build.sh" /opt/qemu-9.1.0`.
Our build used six Ninja jobs and additionally disabled tools, guest
agent, SDL, GTK, strip, download and debug info. Point `QEMU` at
`/opt/qemu-9.1.0/build/qemu-system-arm`. Use a fresh networkless
container per command, no devices, only those scripts, the vendor tree
and **one** read-only input master, plus a writable private output parent.
Each output directory must be new.

```sh
python3 scripts/run_w8_full_movie.py C1.70 "$master170" "$vendor" "$out/a" record absent lever still plain
python3 scripts/run_w8_full_movie.py C1.70 "$master170" "$vendor" "$out/b" unformatted full
python3 scripts/run_w8_full_movie.py C1.62 "$master162" "$vendor" "$out/c" record absent
# On the host, with FFmpeg + ffprobe (tested 4.4) and assertions enabled:
"$py" scripts/check_w8_full_movie.py "$out"/a/{record,absent,lever,still,plain} "$out"/b/{unformatted,full} "$out"/c/{record,absent}
"$py" scripts/w8_recorded_mov.py "$out/a/record/DSC_0001.MOV" > "$out/inspection.json"
```

`--json` on the [checker](../../scripts/check_w8_full_movie.py) with
case directories emits the reference fields. Compare the predicates,
not just a byte hash. A different sequence needs investigation, not
a refreshed golden by default. Published JSON records observations
and hashes, not proof of their origin; full verification requires the
local files. No images, flash, master, private paths or clips published.

<a id="full-lever"></a>
## Expected and observed: lever versus medium

`emulated`, **PASS** for the listed comparisons. Default photo boot
first submits key 3 = 0 in a pair, expanded to a five-entry packet
ending in 4 = 0. No watchpoint change is expected for a zero store.
At the movie lever, the outer single-key caller (Thumb LR
`1029FEA5 / 1029FB21`) submits **3 = 1**. The expansion at
`1023FDAC / 1023FC70` appends 4 = 1, index 3 of 4 at the inner call.
See the [independent bounded producer test](https://github.com/Findefor/Z6ModKit/pull/38)
for the difference between expansion and a committed batch.

The changed word traps after the store at PC `10101A90` on both builds.
The rule sees `1,1,0,0,0,0,0,2`. At the snapshot site the supplied
value, key 4 and `168C` are all 1. The next gate reads
`+35=+18C=1`. Reverting the lever in C1.70 yields a two-entry packet,
4 = 0, rule `1,0,1,0,0,1,0,2` and snapshot input 0. The lever-only
trace visits 1 → 0 → 1 without a recording request. This establishes
the observed live producer, **not** absence of other saved settings or
other producers. Storage readiness is neither necessary nor sufficient
for that transition in these cases.

| Case | Virtual inputs (s) | Observed slot 0 / free bytes | Result |
| --- | --- | --- | --- |
| record, both builds | v20 r25 r28 | type 1, reply `043A0080`, class 5 / 1,065,025,536 | request, successful START and closed file |
| absent, both | same | class 1, no attach reply or space return | key 4 = 1, **no request**, no MOV |
| unformatted, C1.70 | same; zero first 512 bytes only | type 2, `043A0089`, class 3, no space return | key 4 = 1, no request or MOV |
| full, C1.70 | same; 1017 MiB FAT file | type 1, `043A0080`, class 5 / **0**, mdir still reports 1,015,808 | key 4 = 1, no request or MOV |
| still, C1.70 | none | class 5 / 1,065,025,536 | no transition, request or MOV |
| lever, C1.70 | v20 v25 v29 | class 5 / 1,065,025,536 | three transitions, no request or MOV |
| plain, C1.70 | v20 r25 r28 | no additional probes | closed MOV, **not** a second observed START trace |

The negative cases do **not** run the rejected lower request from
#35. They stop earlier in this UI path. The full control tests the
effect of allocation, not the exact reserve algorithm.

<a id="full-closure"></a>
## START → STOP → FAT readback

`emulated`, **PASS** on both. Callers `1045AB75 / 10459CA1` enter
`1045A618 / 10459744`. The specific mode-2 dispatch probe from
#35 does **not** fire. The gate and space read repeat inside the
request. At `1045A69E / 104597CA` the pair at R6 is **(1,0)**,
key 4, `168C`, both snapshot bytes are 1 and class/space are 5 /
`3F7B0000`. After the success store the original R0 output pointer
is in R7 and its byte is 1. This is not just a successful slot query.

Fifty active guards (`C181177C`, state 1) and successful enqueue
returns precede STOP(0); ten more such pairs follow. The retained
C1.70 record also has a state-2 enqueue. Three state-3 guards have
no enqueue. Counts are schedule observations, not sample identities.
The observed close path is `fs_close → switch → moov → join →
joined(0) → close(0)`. An earlier close alone is a false positive.
The subsequent slot-0 space reads are 1,048,641,536 / 1,045,602,304.
After QEMU exits, host mtools extracts the guest-created
`DSC_0001.MOV` from DCIM on that very image. The checker independently walks
the 8.3 directory and cluster chains, compares both FAT copies and
requires a byte-for-byte match to the extracted MOV. No host remux.

| Build and case | Bytes | Distinct IDR pixel hashes | File SHA-256 |
| --- | ---: | ---: | --- |
| C1.70 record | 16,215,121 | 1 | `8621418bd6f546e40559762a783d9ce12221e5ddbbb0002d52def6fd92f74f1c` |
| C1.70 plain | 16,780,141 | 2 | `e6540b0e4824af2e3dc8733297277a2b15d38ed107a6bbd6d4c99e810b78c6ea` |
| C1.62 record | 19,251,897 | 2 | `ab6d9b802ea51799a9bd37bce9e93de0b27334d02a781cc9ca13af44c47209c1` |

<a id="full-integrity"></a>
## Integrity and limits

**FAIL** for fresh frames and complete presentation timing in all
three files. The [independent reader](../../scripts/w8_recorded_mov.py)
bounds the MOV tables and payloads, reconstructs the pin's single-slice
8-bit I_PCM and full P_SKIP subset (not arbitrary AVC), and checks
per-picture hashes against FFmpeg twice. 1920×1080 4:2:0, 51 samples
at 1000/25000 s, stereo 16-bit PCM 48 kHz, 97,920 sample frames.
IDRs 1/13/25/37/49; **46 full skips**. Last picture = IDR 49.
FFmpeg reports 51 pictures ignoring edits but **50** with edits: IDR 1
is preroll, the first visible P picture reuses it. The edit starts
1000 ticks in and overhangs by 1000; the final presented packet has
an extended duration. Nonempty `ctts` runs cover only **17/51**.
Zero composition offsets for covered samples and decode agreement
do not certify missing timestamps, A/V sync or a compliant file.

This supersedes only the **full-machine** admission blocker. The
partial Unicorn case is still blocked. Neither the file nor the
control-path trace proves W3 ownership, a fresh RAW generation, a
specific tone profile, physical safety or recovery. **Hardware NO-GO.**
Next: encode unique source marks, compare successful plane writes
to actual AVC reads and native picture hashes, and hold the media
constant while testing the saved log request versus effective mode.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-full-movie",
  "label":"Cold QEMU movie admission, native STOP and FAT readback",
  "anchor":"full-start",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_w8_full_movie.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py","scripts/verify_movie_file.py"],
  "conditions":"Full pinned QEMU master, synthetic startup and FAT32, modeled lever and record keys, no late calls. C1.70 seven cases, C1.62 two.",
  "limits":"Not reset fidelity, physical recording or recovery. Payload varies; skips and short composition coverage preclude a fresh, timing-valid tone reference.",
  "nodes":[
    {"id":"condition.avc-w8-full-guest","label":"Synthetic power, settings, Ex MCU, scene and codec. No manually supplied lower OPEN or guest filesystem shortcut.","anchor":"full-fixture"},
    {"id":"object.avc-w8-full-admit","label":"R6 admission pair after the in-request check","anchor":"full-closure","space":"runtime-code","addresses":{"C1.70":"0x1045A69E","C1.62":"0x104597CA"}},
    {"id":"claim.avc-w8-live-lever","label":"The lever produces 3=1, 4=1, 168C=1 and +35=1 even without a card.","anchor":"full-lever","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-full-space","label":"A mounted nearly full FAT volume gives class 5 but zero usable bytes and no request.","anchor":"full-lever","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-full-start","label":"The guest returns (1,0), stores success and enqueues with the encoder active without a manually supplied lower OPEN.","anchor":"full-closure","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-full-closure","label":"The same guest stops, joins and leaves a closed MOV on its own FAT image.","anchor":"full-closure","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-full-fresh","label":"All 51 coded pictures in the full guest movie are fresh independently encoded images with complete timing.","anchor":"full-integrity","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.avc-w8-full-pixels","label":"Which IIP output matches actual AVC plane reads under a changing source and does a saved log request reach the effective profile?","anchor":"full-integrity","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-full-movie","depends_on","exp.avc-w8-slot-routes"],
    ["claim.avc-w8-live-lever","limited_by","condition.avc-w8-full-guest"],
    ["claim.avc-w8-full-space","limited_by","condition.avc-w8-full-guest"],
    ["claim.avc-w8-full-start","depends_on","object.avc-w8-full-admit"],
    ["claim.avc-w8-full-start","depends_on","claim.avc-w8-live-lever"],
    ["claim.avc-w8-full-start","limited_by","condition.avc-w8-full-guest"],
    ["claim.avc-w8-full-closure","depends_on","claim.avc-w8-full-start"],
    ["claim.avc-w8-full-closure","limited_by","condition.avc-w8-full-guest"],
    ["claim.avc-w8-full-fresh","limited_by","condition.avc-w8-full-guest"],
    ["question.avc-w8-full-pixels","depends_on","claim.avc-w8-full-closure"]
  ]
}
```

</details>
