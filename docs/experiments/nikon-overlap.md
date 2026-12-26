<a id="nikon-overlap"></a>
# One post-START N-Log image in a closed guest MOV

**C1.62, O only · FHD 30000/1001 STANDARD · stock EG in an offline
model.** The original upper request **does** pass with 1688=1 and
3300=0 in this execution. The programmed N-Log transform outlives
the typed property. A later fresh RAW, FE155, reaches the modeled
encoder and the guest file. **One** unique image, not 15 fresh
frames, not continuous recording, not an EXPEED encoder test. No
forced REC, supplied lower OPEN, pre-roll, retained register state,
substituted address, host remux or separate image producer.

## Prediction and controls

In the [withdrawal matrix](nikon-producer.md#producer-matrix), C1.62
L rejects its first key before the handler, then spends over a second
with admission cache 1:0 and log still effective. If only a stale cache
can allow the key, an independent recheck will stop the request or
run after log is gone. Move the second ordinary press from 42 to
36.350 s; keep the first at 36.086, release each after 100 ms. Ten
initial hashes match L. O has no later input. Compare against L,
the Off restarts in C/J, and both key orders on C1.70. **Do not
stitch evidence across these guests.**

<a id="overlap-accept"></a>
## Acceptance while log is live

**Emulated.** C1.62 O, virtual seconds. The previous
[upper gate](nikon-recheck.md) and [output callers](nikon-output-request.md)
are not changed. The cache tuple below is permission:reason. Typed
and copied fields are ordered 3300,16A5,1688,16BF.

| Witness | Time | Observation |
|---|---:|---|
| First key condition | 36.086603832 | 1/0/1/0, 0:512, no intent |
| Handler → typed 3300=0 | 36.124831016 → 36.125183952 | [0,18] report |
| First new commit | 36.127020368 | 0/0/1/0, **1:0**, gate words 1/1/0 |
| Second condition → intent | 36.353190640 → 36.369200824 | reads that committed scalar |
| Upper request → new commit | 36.452316840 → 36.454172456 | judge LR 104597BB, same live fields and gate, 1:0 |
| Admission → opener | 36.454198280 → 36.575678768 | +A8 clear, +66..68 = 1,2,0 |
| Accepted START | **36.675315032** | **both live and snapshot 0/0/1/0** |
| Movie output call → selector | 36.803100432 → 36.803265728 | stack 1053E155, selector 1, phase 3 |
| 16A5=1 → 1688=0 | 36.805772408 → **36.805797888** | 130.482856 ms after START |
| Other output call | 37.310929104 | stack 1054019D, already Off |
| Job 9 release → MIPU halt command | 37.348172752 → 37.352486192 | old producer still served work after the typed clear |
| Stream end | 37.385265264 | before STOP |
| Internal key → finished | 37.692150416 → 37.692604248 | arguments 2,5, **not** another REC press |
| fs_close → moov → close | 37.786100512 → 37.791536584 → 37.795125648 | guest writer, join and FAT |
| Next completed RGB set | 38.000920976 | Off, after close |

The movie caller resolves before the typed clear. The later display
caller cannot explain that first clear. Timing does not identify every
writer or the ultimate cause of the internal stop request. Distinguish
the [job-9 work ordinal](nikon-job-route.md#job-route-overlap), developer generation and FE number.

<a id="overlap-pixels"></a>
## First fresh job versus first actual encoder read

**Register and model evidence.** Six complete padded N-Log ROM
windows were loaded by 31.844880216. No replacement through the
old stream's end. All 165 numbered FHD jobs match the full measured
N-Log fingerprint, not just RGB: two matrices, site gains, pre/post
values, tone offset and four gain windows. Exposure factor 1, green
4103/4103, not the C1.70 exposure transition. No claim about true
photometry. The [FE and MIPU replay](nikon-live-color.md) is a
check of the captured source, never an input to the guest.

* 21 new jobs FE145–165 before STOP. **Four** (145–148) precede the
  clear. Each has two W8 stores, but for FE145 the W1 evaluator reads
  a different W8 base; FE146/147/148 have matching scope. No real
  AVC load of those four. In particular DI index 4 matches the FE148
  W1 dump, but it is a counterfactual tap, **not** a picture load.
* In the 21-job interval 15 have W1 of matched scope, two have no
  same-development store for the selected base (145,149) and four
  have no W1 evaluation (153,157,161,165). These are not 15 distinct
  published images. The first actual AVC load is of **FE155**, not
  the first fresh job and not FE156, the newest RAW then available.
* FE155 is **after** the live clear. The full actual transform and
  wider stream are still N-Log. A stricter hypothesis requiring
  1688=1 **also at acquisition of the published picture** fails.

| FE155 → published sample 1 | Witness |
|---|---|
| 37.018221376 · RAW12 | 2022×1138, pitch 3040, mirror mask 15, used 4. 3,435,200 compared bytes, zero mismatches. Rebuilt RAW and both developer plane digests match. |
| Develop 158 → W8 | Both rings store 1130 Y and 565 C rows each. Selected EDB82C00 / EDEC5020, pitch 3024. |
| IIP turn 155 | Sealed row history: 75,090 reads, single current MIPU writer over the tracked W8 footprint, no mixed rows. W3 computes through unit 2Dh, W1 reuses it. The separate 164,696 outside bytes are not asserted to be fresh W8. |
| 37.044426848 · W1 | A0590000 / A078FE00, successful 2,073,600 Y + 1,036,800 C bytes. Marker 155 and both plane hashes match the captured NV12. |
| 37.051658872 · PX read 0 | Slot 0 programmed at 37.018298128 / 37.018298248. Both planes read successfully, 7.232024 ms after W1. Last overlapping W1 matches both hashes. DI is only an extra comparison. |
| VCL → guest MOV | Exact slice SHA-256 ed5aa14060244367f04a3ebf31464f351f4045ba4ed655a733c223763afebe1f. Both FAT copies, directory entry and cluster contents checked. |
| Independent decode | NV12 SHA-256 647e80d7de00fdd267591e3aa4bf68a498a37b80fbbbf3abd3aa77fbeb01ebe8, identical to W1 and input 0. |

**Publication PASS for one source. Continuity FAIL.** The unchanged
QEMU AVC model reads a picture at IDR, not at every sync. One I_PCM
followed by 14 P_SKIP samples. The edit hides the first sample; all
14 shown pictures refer to it. Native sample parser and FFmpeg with
and without edits agree. 1920×1080, 8-bit 4:2:0, 15 coded samples,
0.5005 s, 24,024 stereo PCM frames. No scene-sync claim. MOV
3,299,379 bytes, SHA-256
dc6b3cdc4b3e7e9babde8ee631dfd5b64c2d74644b5dc6a51af9100423b505d0.

**Do not trim the trace to fit.** 19 successful enqueue observations,
20 modeled VCL emissions before STOP, 23 before close, **329** by
48 s. Model sync continues after close. Of 22 observed IDR reads only
the first binds to an observed W1. The guest publishes the first 15
samples, not the entire model tail. Writer close is not an AVC drain
or evidence that 329 frames were recorded.

**Failed pilot and repetition.** C1.62 M used the same first two keys
and added 41 s. The first file closed without the latter key. That
key started another recording; the diagnostic failed at its first
sync. Host **FAIL**, no complete envelope. Read-only extraction
from that guest's FAT gives the identical first MOV (compared
byte-for-byte). O omits the late press and independently passes the
whole proof, including both host pauses and exits. No frame or
missing witness is borrowed from M.

<a id="overlap-controls"></a>
## C1.70 transfer test

**Negative.** S uses exactly the two key times of O. The handler
runs at 36.083413880, **before** the key. 1688 clears at 36.089746960.
The 36.092477392 condition consumes 1:0; only the **snapshot** still
contains log. Intent 36.100758496. The second key at 36.350367880
does not generate a second condition. The recheck admits Off at
39.602210600; accepted START 39.828787272. The 244 active
jobs through 48 s are Off. No STOP, so closure BLOCKED; host PASS.
The starting flash cannot be shared across builds.
[Adjacent timings](nikon-producer.md#producer-matrix) also fail to
reproduce O even when the first key is denied. These are schedule-
and observer-specific negatives, not a C1.70 impossibility result.

## Reproduction and limits

Use the [producer setup](nikon-producer.md#producer-matrix), same
observer as A–F, `drop`, `nlog`, schedule `single_162` on C1.62
and `same_pair` on C1.70. `$model` is the pinned qemu-expeed
`qemu/` source directory, including `z6ii_fw.h`. The C1.62 pixel
checker rejects a different build and verifies the master inside
the private flash. C1.70 S is checked with the producer matrix.
O log prefix c26fd9690ad4; failed M 84ddd3a1e3d2; S 680aab6047b9.

```sh
python3 scripts/check_nikon_overlap.py "$P/162O" --model "$model"
python3 -m unittest discover -s tests -p test_nikon_overlap.py
```

Ten altered O observations (live flag, copied flag, +A8, key,
cache reason and gate, opener, clear time, caller, 3300) all fail.
Public negatives include wrong C plane, short store, earlier job,
DI slot in place of PX, mismatched generation, invalid skip and
altered slice. The workflow tests functional image provenance, not
tamper-proof logging.

Independent review found two false passes in the original O check:
removing both FE145 stores still left a null marker, and truncating
sync/read/NAL observations at index 30 preserved the closed MOV.
Both are now rejected. Check **all** 21 W8 pairs, the 17 W1 outcomes
by development, candidate, marker and status, and the complete 48 s
population (329 emissions, 22 IDR reads), not only the published IDR.

<a id="overlap-w8-rows"></a>
### Stage 35 · Are the two W8 stores independent within each job?

**Static and emulated, C1.62 O.** Distinct Y bases do not imply
disjoint writes. Predict that moving ring 1 onto ring 0's final C
row will pass the old check but fail the revised check even for one
shared byte. Exact adjacency must still pass. This is a validator
test, not a change to the guest.

The model writes each Y row and, for the first 565 rows, its C row.
The [store observer](../../patches/nikon-fidelity.patch) counts
successful writes per plane. For each of 21 jobs, compare 3,390
half-open intervals starting at plane base + row × 3024, length
2014. Exclude the 1010 padding bytes. All jobs use the same two
disjoint address spans, including the gaps between rows:

| Ring | Y | C | End exclusive |
|---|---|---|---|
| 0 | EDB82C00 | EDEC5020 | EE065E3E |
| 1 | EF5A6A00 | EF8E8E20 | EFA89C3E |

The same addresses recur at 21 strictly increasing job times.
Each pair is written in order 0 then 1 at the same virtual time.
FE165 is the last observed writer in this W8 population, not
necessarily the last writer across all devices. The FE155 read
history above is separate evidence. No simultaneous cross-ring
alias in O; no inference about other layouts or hardware.

On synthetic jobs and the parsed O population, move Y1 to C0
and adjust C1 by the same displacement. For FE145, 153 and 165
the original checks accepted all cases. Both revised checks reject
the first C row and the final row with 2014, two or one shared
bytes. Starting exactly after the final row passes. Starting after
the first row still hits subsequent rows. The full O checker with
the same final-row edits to in-memory store records gave nine
rejections and three adjacent passes. Unmodified O and the C1.70
producer matrix including S replayed byte-identical JSON. S is a
regression control, not a positive test of this O-only criterion.

**At the end of stage 34.** Firmware: a reproducible window on the
primary build, its scheduler preconditions and the cause of the
internal STOP. Model: uninterrupted input provenance beyond one IDR.
Hardware: real sensor timing, packing, encoder reads and the camera's
ability to sustain simultaneous work. Next compare the competing
display and first-key handlers and the source of +AC on each side
of that window, without overriding decisions or keeping a graph alive.
See the follow-up [dispatch comparison](nikon-stream-order.md),
[history and lane evidence](nikon-stream-cfg.md), [second IDR](nikon-stream-boundary.md)
and [internal key](nikon-stream-stop.md). The latter is not evidence
that a phase-4 job had already been posted.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-overlap",
  "label":"Two ordinary requests around HDMI withdrawal: admission, first fresh IDR and guest publication",
  "anchor":"nikon-overlap",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_overlap.py","scripts/check_nikon_producer.py","scripts/run_nikon_producer.py","scripts/relink_nikon_producer.py","scripts/check_nikon_rec.py","scripts/check_nikon_cold.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_reverse.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_lineage.py","scripts/check_nikon_live_color.py","scripts/check_nikon_exposure_profile.py","scripts/check_nikon_nlog_scale.py","scripts/check_nikon_color_fidelity.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py","scripts/run_nikon_ddc.py"],
  "conditions":"Ready virtual card, ordinary HPD fall at 36 s, REC keys at 36.086 and 36.350 s. O on C1.62 and S on C1.70.",
  "limits":"Only O yields a positive. Its 21 store pairs, 17 W1 outcomes and 329 emissions with 22 reads are replay checks, not publication counts. S is a negative admission-timing observation, not a closed file. Model sensor, MIPU, IIP and I_PCM/P_SKIP AVC. Not continuous, no hardware claim.",
  "nodes":[
    {"id":"claim.nikon-overlap-start","builds":["C1.62"],"label":"With 3300 clear and 1688 still live, O passes the key condition and upper recheck and reaches accepted START on the ready card.","anchor":"overlap-accept","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-overlap-transfer","builds":["C1.70"],"label":"At the same key times S admits while 1688 remains live.","anchor":"overlap-controls","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-overlap-picture","builds":["C1.62"],"label":"FE155 after START and after the typed clear still uses the measured log registers. Its current W8 and W1 feed the IDR in the closed guest MOV.","anchor":"overlap-pixels","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-overlap-w8-rows","builds":["C1.62"],"label":"The two W8 rings write disjoint active rows in each O job. All 21 pairs reuse those addresses at different times.","anchor":"overlap-w8-rows","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-overlap-typed","builds":["C1.62"],"label":"The actual published source was acquired before 1688 cleared.","anchor":"overlap-pixels","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-overlap-continuous","builds":["C1.62"],"label":"All 15 stored samples in O have independently fresh sources.","anchor":"overlap-pixels","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.nikon-overlap-stop","builds":["C1.62"],"label":"Does the observed refill-error path to the internal 2,5 key and STOP generalize beyond the O schedule?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-overlap","depends_on","exp.nikon-producer"],
    ["claim.nikon-overlap-start","supports","question.nikon-lifecycle-overlap"],
    ["claim.nikon-overlap-start","depends_on","claim.nikon-recheck-bl"],
    ["claim.nikon-overlap-start","depends_on","exp.nikon-output-request"],
    ["claim.nikon-overlap-picture","depends_on","claim.nikon-job-overlap"],
    ["claim.nikon-overlap-picture","depends_on","claim.nikon-overlap-w8-rows"],
    ["claim.nikon-overlap-transfer","depends_on","claim.nikon-producer-drop"],
    ["claim.nikon-overlap-picture","depends_on","claim.nikon-overlap-start"],
    ["claim.nikon-overlap-picture","depends_on","claim.nikon-live-color-raw"],
    ["claim.nikon-overlap-picture","depends_on","claim.nikon-lineage-decoded"],
    ["claim.nikon-overlap-picture","refutes","claim.nikon-overlap-typed"],
    ["claim.nikon-overlap-picture","refutes","claim.nikon-overlap-continuous"],
    ["question.nikon-overlap-stop","depends_on","claim.nikon-overlap-start"]
  ]
}
```
</details>
