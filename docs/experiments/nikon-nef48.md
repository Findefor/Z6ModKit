# Two Nikon NEF jobs per wide preview frame → one guest NLC8

<a id="nef48"></a>

**Stage 48 · offline only.** This is an experimental **guest** recorder,
not a new stock movie mode. The unmodified EG modules are the same as
[stage 47](nikon-route47-direct.md), loaded at 10020000 hex. The
[RAM-only preview intervention](nikon-route47-direct.md#route47-trials)
is unchanged; no HDMI sink, no REC key, no AVC, no MOV writer, no audio.
The laboratory signals a request; it does not supply live pixels or
host-assemble the resulting file. No camera, PTP, installable image or
hardware throughput claim.

**PASS** for at least three new generations per file on each build.
C1.70: five, not seven, in the measured matched window. C1.62:
seven of seven. **Neither build reached 25 consecutive frames.** The limiting
selection is observable upstream of encoding. See the [archived assignment and
reuse analysis](nikon-nef48-side.md) for what the historical series
can and cannot establish.

<a id="nef48-boundary"></a>
## Division of work

1. **Nikon firmware in the stand:** downstream mode 21, preview job and
   register programming, N-Log register fingerprint, [NEF queue, handler,
   RAW programming, IRQ and return](nikon-nef48-service.md#nef48-chain),
   then file service and virtual media. Two separate single-plane requests;
   the opaque context is not a hardware job ID.
2. **Diagnostic model:** test chart → sensor RAW12 → the stage-47
   pre-byte tap → full-height W2 at pitch 2880. Y repeats within each
   horizontal pair; Cb and Cr are sampled on every row. It does **not**
   demonstrate 12-bit W8, that the selected W8 bytes were read, full
   spatial resolution, or this scaler on silicon. The existing
   [RAW device](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_raw.c#L75-L105)
   chooses 12 bits by pitch/width, runs the software NEF model and schedules
   completion 1000 virtual microseconds after the truncated start clock.
   No change to format selection, errors, byte limit or scheduling.
3. **New volatile task:** [frame()](../../scripts/nikon_nef48_guest.c)
   runs in the stage-47 selector context. Require a plausible source and
   one of the six observed SIDE slots, two pitches, rectangle and offset.
   Never redirect an address, hold the preview buffer, bridge a gap or
   take a later frame to replace a refusal. Copy into one private pair
   (D1800000); stage two encoded streams in one packet (D2000000).
   Sequence = accepted request ordinal within this one uninterrupted
   attempt. Stop on the first invalid tick or pointer, finish only a
   complete pair. Write at most once per packet to the same descriptor
   and close it. File descriptor zero is valid.
4. **Host:** observe and independently read back. No pre-roll or RAW
   injection from previous runs in any live arm. The isolated service
   control below deliberately uses a previously captured frame.

<a id="nef48-control"></a>
## Positive and negative controls

The supplied **host-made** reference (SHA-256
`8f1c26ec169ba23769d1a10ea7f745064a7cf4a89ba398878a9e9e5ee96d83a0`)
is not a guest capture. The single 3,387,392-byte NLC8 has Y/UV sizes
1,824,931 / 1,558,996, UV offset 1,825,024. Compare all codes to
Y=7x+13r, Cb=3k+11r, Cr=4095−5k−17r (mod 4096). PASS. Two readers:

* Unchanged [ztools decode and signature](https://github.com/JKWTCN/ztools/blob/720a777f9ebb571e01cdcd201f71810626ec4195/src-tauri/src/nlc.rs#L138-L225)
  and [unpack](https://github.com/JKWTCN/ztools/blob/720a777f9ebb571e01cdcd201f71810626ec4195/src-tauri/src/zrv_engine/zrv_nef.rs),
  compiled locally with Rust 1.85.1, file/stdout adapter, inert Tauri
  progress channel. No GUI, audio or application export tested; these
  external sources are not vendored. FFmpeg FFV1 level 3 round trip to
  `yuv422p12le` matches the decoded reference SHA-256
  `66ad5fe1f8c9740922de2abc0a8ae94b97acd9fd38e4320bc61717ab861d1606`.
* Independent [bit cursor](../../scripts/check_nikon_nlc48.c) and
  [strict parser](../../scripts/check_nikon_nlc48.py). No best-effort
  tail salvage: validate every 64-byte header, 25/1, FHD, sequence,
  zero gap, UV alignment 64, span alignment 4096, complete stream,
  zero pad bits and exact EOF. Check sparse signatures **and** full
  unpacked hashes against independently reconstructed W2. Changing
  packed byte 5000 leaves the 432-byte signature sample unchanged.

With the [unmodified compressor](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/nef_model.c#L62-L110)
in isolation, NumPy 2.0.2 default_rng(47), uint16 random 1080×1920
codes in [0,4096), tight little-endian pairs: **4,270,944** bytes under
6 MiB, full decode exact; limit 3 MiB returns **3,145,728** bytes,
exact prefix, decoder refuses it. Guards intact. Noise is not a rate
estimate. Just 35,328 bytes headroom over the packed input; quarantine
a result **equal** to capacity even if the driver says success.

**Archived service control.** Fresh boot, load only the checked FE11
pair from the corresponding stage-47 Task card, Y then UV. Same stable
private input throughout. Preserve the good packet in separate RAM,
then run three more pairs, fresh successful Y before each UV fault.
No file in this arm. Compare every 2,073,600 samples per plane.

| Build | Y bytes | UV bytes | Full decode | Stale / cap / lost receipt |
|---|---:|---:|---|---|
| C1.70 | 1,313,770 | 1,307,028 | exact | all rejected |
| C1.62 | 1,313,776 | 1,305,003 | exact | all rejected |

The control checks the rejection at the return from the second job.
The archive arm never calls the file writer even for its good pair;
it is **not** a card-write failure injection.

* All-zero category lengths on UV: model −1, **zero** rows read,
  no output transfer, previous Y byte count still visible; completion
  IRQ **and** nominal success callback. The poisoned destination
  prefix did not change. The guest rejected it. This counterexample
  belongs to this model, not to the physical encoder.
* UV capacity 4096: exact prefix of the good UV, success callback;
  equality with limit rejected. Guard checks before and after each
  destination and a changed-prefix test are necessary but not a proof
  of arbitrary stream integrity. The offline full decoder is essential.
* Withhold terminal delivery in the experimental UV callback after the
  real firmware return. Actual bytes correct, 100 ms timeout, no
  publication or pending-buffer reuse. This simulates lost notification,
  not a spontaneous IRQ failure. D[26] is not a verified pixel count
  here; the model does not update RAW+19C.

<a id="nef48-life"></a>
## What was observed, not inferred

The [observer](../../scripts/relink_nikon_nef48.py) wraps, never replays,
the model's input and output functions. Match post, opcode dispatch,
driver, start, source, destination, geometry, predictor 512, lossless
flag, 1080 ordered reads (SHA-256), one actual encoded store, count,
IRQ 121, callback context and copied status. Cross-check both stream
hashes in the **guest file**, FAT32 copies, root entry and unshared
exact cluster lengths. Independently recompute from the measured FE and
N-Log registers using the [stage-47 point reference](../../scripts/check_nikon_route47_samples.py).
No header label, menu indication, IRQ or signature suffices.

From the successful full W2 write through the final copy boundary,
reject even a partial intersection with either active plane. The observer
records contiguous address_space_write intervals (same status and
virtual time) for the monitored physical ranges from 33.8 s, plus
translated CPU stores by EG PCs 10020000…123FFFFF and the experimental
D1004000…D1005FFF task, by **virtual** address. Copy boundaries are
guest witness stores and 48 MHz timestamps before Y, between Y and UV,
after UV. Counter and selected base must agree before/after. This is
not an all-address lease: aliases, other PCs, direct host mappings
and writers bypassing those callbacks are not excluded. An exact NEF
read and comparison to independently expected pixels are separate
checks, not a way to ignore an observed overlapping write.

<a id="nef48-live"></a>
## Cold boots: don't select a successful suffix

Prediction: if compression or the file queue causes the first missed
turn, removing that work should move the first invalid selection.
Use the same virtual 34.155 s request and target seven. The earlier
uncompressed series used a different trigger and multiple files; it
is a reference, **not** a matched fourth arm. For the new arms, compare
the same chart, guest binary and observer, counters and full expected
plane hashes. Copy-only has a boundary witness and signatures, not
an independent full read of the private copy. Adding NEF without file
publication checks the input read and stream hashes, not a closed clip.

| C1.70 operation | Complete FE / IIP | First refusal | Worst copy | Worst whole request |
|---|---|---|---:|---:|
| 2 · copy only | 8–12 / 1031–1035 | 13 / W2 | 12.841 ms | 12.856 ms |
| 3 · + NEF | same five | same | 14.066 ms | 19.092 ms |
| 4 · + file | same five | same | 13.765 ms | 18.644 ms |

Identical arm tick 1,639,442,191; same five addresses, timestamps,
FE-based hashes and guest signatures. Both compression arms have
ten identical corresponding NEF stream hashes. Neither no-file arm
is credited with a decoded clip. The maxima are observations, not
monotone costs. In the NEF-only arm the worst Y submit → UV callback
/ UV receipt was 4.721 / 5.465 ms.

C1.70's first, separate 34.755 s scheduling test asked for the
[historical FE23…29 interval](nikon-nef48-side.md#nef48-gates). Only
FE23–24 / IIP1046–1047 were present (5,242,880 bytes, both decoded).
No independent arm timestamp in that pilot. **FAIL**, no suffix added.
FE25 already had CFDD2200 in the ring at 34.654571528, before this
request. The archived 100-file run instead published EC3FC800 at
34.697191000; the archived-input service arm published D00D6600 at
34.776542256. Same FE25 plane hashes, different assignment. A timing
window is not a reservation.

**C1.70 matched test.** Measured signal 34.155045646, before RAW8
at 34.157298568. At 34.176789504 the firmware had **already assigned**
CFF54400 to FE13, before the first captured W2 completed at
34.192101896, let alone either NEF request or file write. First refusal
IIP1036; close returned 3.627 ms after the refusal check. No need to
impute a full file queue to explain this loss. The earliest later
address-space write touching an accepted plane was 80.004448 ms
after publication. A later 589,824-byte Y overlap on FE9 is a partial
write, not a new complete frame. Do not turn the observed minimum
into a safe copy deadline.

### Why the assignment can be wrong before capture

The [archived audit](nikon-nef48-side.md#nef48-origin) can identify a
publishing record and its word epoch, **not** the exact object that
supplied that record. Even the new item48 probe only sees a shadow
word. To distinguish an already different object from a fault after
the copy, add [register probes](../../scripts/build_nikon_nef48_owner.py)
at the earlier constructor stores, dequeue paths, callback and record
load. Same guest and model. Require the exact retained source trace,
not an inferred address from a nearby run.
[Join](../../scripts/check_nikon_nef48_owner.py) FE11–128 only, matching
a specific SIDE call, record, pool, CPU, pop/fill, object, 68-hex-byte
copy, loaded Y and publication before selection. PC pairs C1.70 / C1.62:

* 10308CE4 / 103084AC and 10308D04 / 103084CC: store R1 at
  R0+2C and R0+30. R4/R2 are the width/height just stored at +22/+24.
* 102CE492 / 102CE0DE: pop at pool+70; alternate replenish at
  102CE48A / 102CE0D6. Join R0 at the common return and at BLX
  (102CE4A0 / 102CE0EC), R1=record, R2=copy function, R4=pool.
* 102BF7A6 / 102BF3F2: loaded Y in R6, array R1, row R4−1.
  Verify shadow row and the eventual channel 2 store and selection.

**C1.70**: adding the observer gives the identical entire FAT image
as the five-frame arm. FE13: CPU0 first programs C2D11038 for
1920×1080 with EC3FC800 / EC738100. The **same object address** is
programmed again for 1024×576, CFF54400 / D0015400. CPU1 pops
C2D11038 from C235E300+70 into record C235F72C. The subsequent
channel 2 load yields CFF54400, published at 20102308 and selected
at 34.392113016. But W2 still uses +33B900, **not** the second
constructor's +C1000. This is a descriptor mismatch before submission,
not just a slow copy. No inference that one live lease spans both
constructors or that the second assignment is itself a firmware bug.

Across 118 selected words, 117 pops / one replenish. 110 in set;
all eight outside were pops. The same wide → small constructor
pattern with the selected small Y occurs at 13, 22, 33, 34. At
14, 17, 25, 26 the last observed constructor alone does **not**
explain the selected value. These observations cannot be attached
retroactively to different historical allocations.

**C1.62**, early target 25: 117 pops and one replenish, 114 in set;
four outside, all pops. First refusal FE21 (IIP1043): C2D172F8
programmed with EAA20000 / EAD5B900, then CFDD2200 / CFE93200
(1024×576), popped from C235B6C0+70 to C235CAEC; published
34.500133480, selected 34.712130808. The wide → small pattern
also appears at FE25 and FE34, not FE33. Removing just the FE21
pop witness causes rejection. Unlike C1.70, FE13 here selects
EC3FC800 after a wide construction.

Next: observe writes to the old object's +2C between its last full
construction and the +70 pop, including allocator release and reuse.
Distinguish a stale reference from a legitimate new lease and missing
modeled completion before proposing a correction.

<a id="nef48-results"></a>
## Independent reading, timing and conclusions

| Matched target 7 | C1.70 | C1.62 |
|---|---:|---:|
| Closed consecutive images / target | 5 / 7 | 7 / 7 |
| FE / IIP | 8–12 / 1031–1035 | 8–14 / 1030–1036 |
| Frame spans (bytes, max) | 2,625,536 | 2,621,440 |
| File size (bytes) | 13,111,296 | 18,350,080 |
| Max compressed plane (bytes) | 1,314,202 | 1,314,207 |
| Max copy (ms) | 13.765 | 13.410 |
| Max post → RAW model entry (ms) | 0.307 | 0.254 |
| Max Y post → UV callback / UV observed back in caller (ms) | 4.146 / 4.899 | 4.165 / 4.913 |
| First open window (ms) | 0.092 | 0.273 |
| First synchronous write / max later (ms) | 0.402 / 0.477 | 0.380 / 0.517 |
| Max total frame request (ms) | 18.644 | 19.064 |
| W8 address not current among accepted | none | FE13 |

These are **virtual** times, not wall-clock throughput. Post → model
includes scheduling and setup. No asynchronous guest file backlog:
one outstanding synchronous write, each with corresponding drain
and flush and exact length. Internal filesystem queue wait is bounded
by the write window, **not** separately timed by the PC probe.
The measured C1.62 signal was 34.155026604 s. A selected W8 address
match is neither a read nor a requirement for the stage-47 pre-byte tap.

Matched file SHA-256, then concatenated planar readback through FFV1:

* C1.70: `6200b03184aa12faca2b4b647615498fd582bd480fe2968f6d57bf2fb4efc0e8`,
  `4a634bde0fcae9af451a5ee7c3be1db479c4d513d1d220ce74f751ad189e7d65`.
* C1.62: `0e76e8906c21994aa9546b346ce6db6be0ec43f8f21bc4b9cebe8d8c9a53b440`,
  `4e0b47b4efa08e02a7bbd5d7780c50c41ceaf5d1322f6b62262212c2a8de83cf`.

**Longer attempts, no splice.** On C1.62 the early target of 25
ended at 13 (FE8–20, IIP1030–1042, 34,074,624 bytes). FE13 and FE17
do not select the current W8 base. Both readers and FFV1 agree
on all 13 full frames. File SHA-256
`9599e7e1eae0e84e5f75b3efe211654aa713083c83e16e42354cf0ec2edf8a04`,
planar `f1a3e3e404f98a41b3fc3aad0da3c8568c52a62eb2dc17eafe7443c54bcaccb9`.
Worst copy 13.936 ms, post → model 0.311 ms, pair 4.335 / 5.056 ms,
whole request 19.427 ms, max stream 1,314,207 bytes, first / maximum
later write 0.380 / 0.517 ms. Close observed 18.335 ms after refusal.

In the C1.70 object probe after the early file closed, FE35–128
had a long run of eligible assignments. Test a new boot with no
earlier capture, one fixed signal at 35.475 s before FE41. No
skipping or re-arming on the first failure.

**C1.70 late target 25: 0/25**, no NLC. Request 35.475045646 s,
RAW41 at 35.477371960, IIP1064 at 35.512175288. The W2 word
EBD85600 was in set, but the **W8** word C2D37869 written by CPU1
at 35.297172592 was already unaligned. Window 8 refused, then the
guest stopped at its first guard: no copy, submission or file open,
no NLC in FAT, host exits 0/0. Neither a request nor an earlier
observed long eligible window guarantees delivery in a different
execution. The same FE13 small assignment occurs even without any
early file here. No attempt at 100 on either build: neither passed
25. A zero-frame run is a negative observation, not a short clip.

The late-arm W8 mismatch has a phase. Over the same FE11–128
probe window all 12 implausible W8 words are FE33,41,…,121
(stride eight), ring 20102220. The value is already present in
R6 at the channel-8 load before the ring store. FE41: array
C235F34C, shadow C237815C; the early object arm has the same
two addresses but ED7FAC00 in R6. Within FE41…57 and separately
FE65…121 the implausible pointer increases by 990 hex each cycle.
Turns after FE41 are passive observations, **not**
additional recording attempts. Trace that record's writer before
inferring any relation to allocation or changing the gate.

NLC8 little-endian pairs and low nibbles of Y, Cb and Cr match
point by point. The FAT reader never synthesizes packets. The actual
ztools core plus FFV1 round trip is an additional comparison, not
the producer. Negative readbacks: reject a lost middle packet,
swapped UV **with its corresponding sparse signature**, a stale
image tested against the next source, an incomplete final block,
an extra stream byte, and a one-bit change at packed byte 5000.
A completely omitted last packet needs an external expected count.

Track both cores: CPU0 posts, CPU1 dispatches, CPU0 reaches IRQ 121,
CPU1 delivers the callback. That is a split of guest software work
around **one** modeled RAW block. It is not evidence that two EXPEED
processors alternate pictures. The [Z7 II still-photo hypothesis](https://github.com/JKWTCN/z7ii-extensions/pull/84)
does not justify changing scheduling here. Unlike a [repeat-slot
filter](https://github.com/ADTouGou/z7ii-extensions/blob/2f7b346b447da4f5f7b2ace102b2ea9f6e021c59/extensions/plugins/movie_log3g10/capture.c#L540-L565),
reusing an address does not remove a turn from the denominator.
Adjacent equal nonzero slots in the historical 157-turn windows: zero.
Neither 25p sustained throughput, a safe additional pool, a recording
button implementation nor physical 12-bit N-Log follows.

<a id="nef48-replay"></a>
## Reproduction and limits

Use [host storage admission](../research-storage.md), stage `nef48`,
30 GiB floor, one heavy job, fresh sparse card, 16 GiB peak for a cold
run. No writable reference mounts. Count the complete VM process tree
and potential dense image. Explicit full capture only for inherited
FE / IIP / publication probes needed to exclude an intervening write.
Preserve interrupted/negative runs separately.

* [Build](../../scripts/relink_nikon_nef48.py) in the private
  [stage-47 layout](nikon-route47-direct.md#route47-direct), the
  same two selector binaries and read-only Linux build, fresh /out.
  The observer must yield qemu-system-arm
  `e5ae4a20fbf8b950841b1f1d8a72e50dc93a8463d940ea33efccd8ddbbe1d880`,
  plugin n48.so `e0c14412a437a95960ac5d0a5be4e4ccad6beeb027c68633b10518ac03df6e3e`.
  The optional object supplement uses the same QEMU with plugin
  `a0c9bebed4a3472e0f21336328b5497431eb971e980fb04a3311d1e59b948ebc`;
  additionally run `check_nikon_nef48_owner.py FOLDER --log-sha256 LOG`
  for its 39 s runs. Do not mix the traces.
  Collect FC, R47, D47 and FE/profile markers as before, plus N48.
  Fold adjacent N48 dma lines **only** for consecutive addresses of
  identical virtual time and status, preserving order as
  `N48 range NS DECIMAL_BASE SUM_BYTES STATUS CALLS`. Flush on every
  other line and EOF, before filtering.
* Same volatile task build as 47, with `NEF48_SYNTHETIC_GUEST`
  and LANE=170 or 162. Place .text.entry first, then .text* and
  .rodata*, discard .ARM.exidx*, require <8192 bytes and entry
  D1004000. Monitor pins, both guest pins and logged sources are
  checked separately. For the live arms the harness timestamps the
  signal from the low 48 MHz counter into receipt word 7, then writes
  (mode × 256 + target) to word 6. The selector consumes it. Use
  the stage-47 On preview, C02=5, 37.6 s baseline due, virtual
  39 s end, witness at 38.41 s: 256×max(5,target+2) bytes at
  D1007000, 128 at D100F800. No later re-arm. For the isolated pair
  only: mode 1, target 1 at 34.28 s, input from Task FE11 and
  additional snapshot of 6,295,552 bytes at D2800000. These are
  laboratory scratch addresses, **not** a device memory map.
* Keep source/boot seals, task receipt, schedule, points, DDC, FAT
  image and per-generation registers. With the pinned Python and
  TMPDIR in guarded scratch, verify the original manifests first;
  supply independently retained SHA-256 values for points.log,
  witness.bin, inputs.sha, boot.sha (in that order) to
  [the verifier](../../scripts/check_nikon_nef48.py):
  `FOLDER MASTER --seals LOG WITNESS INPUTS BOOT --model MODEL --scene SCENE`
  or `--archive TASK_FOLDER` for the pair. Do not recover absent
  measurements from the JSON report. Use `--expect-empty` only to
  reproduce the C1.70 late initial refusal (35.475, 4 × 256 + 25).
  The ordinary clip check rejects this run; both segment and target
  remain FAIL. Reopen the FAT root entry and
  compare full byte identity before keeping an extracted copy.
  Production and verifier are separate; zero process exit alone
  does not accept a clip. For a separate NLC-only check use
  `check_nikon_nlc48.py PREVIEW.NLC REFERENCES`, where REFERENCES
  is a JSON array of packed [Y, UV] SHA-256 pairs in source order;
  compare its planar SHA-256 to the independently decoded output.
* Stage 47's `continuous` now additionally tests FE, capture count,
  both distinct hashes, RAW and IIP intervals and build-specific
  phase. Its BIN files are not compressed. For this stage,
  publication, full decode, sample equality, cadence, length and
  proven post-signal delivery are distinct assertions. Use the
  measured chart periods 40,002,224 or 39,989,168 ns; RAW→IIP
  34,803,328 / 35,043,328 ns. A gap common to both clocks does not
  cancel in the interval test. Do not extrapolate these fixture
  constants to hardware.

<details>
<summary>Evidence graph · sequential NEF and closed NLC8</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nef48",
  "label":"Two original NEF submissions and one closed preview NLC8",
  "anchor":"nef48",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nef48.py","scripts/check_nikon_nlc48.py","scripts/relink_nikon_nef48.py","scripts/check_nikon_route47_direct.py","scripts/check_nikon_route47_samples.py","scripts/build_nikon_nef48_owner.py","scripts/check_nikon_nef48_owner.py"],
  "conditions":"Isolated preview, volatile guest recorder, stage-47 pre-byte model, RAW12 chart, no HDMI, REC, AVC or MOV.",
  "limits":"Short modeled segments only. No sustained throughput, physical W8 packing, all-writer ownership or stock recording claim.",
  "nodes":[
    {"id":"condition.nikon-nef48-tap","label":"Wide 4:2:2 tap before legacy byte quantization; repeated horizontal luma samples.","anchor":"nef48-boundary"},
    {"id":"claim.nikon-nef48-return","label":"A success callback and a plausible returned length suffice to prove the current UV job wrote its payload.","anchor":"nef48-control","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nef48-pair","label":"The original NEF service accepts separate Y and UV jobs from a stable archived pair and the modeled streams decode exactly.","anchor":"nef48-control","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-nef48-file","label":"The volatile task can publish at least three consecutive post-signal W2 generations in one lossless NLC8 on FAT.","anchor":"nef48-results","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-nef48-gap","label":"NEF or file backpressure is necessary for the first C1.70 FE13 loss in the matched arms.","anchor":"nef48-live","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nef48-rebuild","label":"A wide object address is reused by a small constructor before the SIDE pop and the small Y reaches wide W2 selection at the first refusal of the probed early files.","anchor":"nef48-life","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-nef48-late","label":"A later fixed signal before FE41 reproduces a 25-turn eligible window observed after the early clip in another boot.","anchor":"nef48-results","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-nef48-lease","label":"Can a full sequence of verified SIDE record and backing lifetimes be maintained without changing addresses?","anchor":"nef48-life","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-nef48-pair","depends_on","claim.nikon-nef48-service"],
    ["claim.nikon-nef48-pair","supports","question.nikon-route47-nef"],
    ["claim.nikon-nef48-return","depends_on","claim.nikon-nef48-service"],
    ["claim.nikon-nef48-file","depends_on","claim.nikon-nef48-pair"],
    ["claim.nikon-nef48-file","depends_on","claim.nikon-route47-task"],
    ["claim.nikon-nef48-file","limited_by","condition.nikon-nef48-tap"],
    ["claim.nikon-nef48-gap","depends_on","claim.nikon-nef48-ring"],
    ["claim.nikon-nef48-rebuild","depends_on","claim.nikon-nef48-ring"],
    ["claim.nikon-nef48-rebuild","supports","question.nikon-nef48-owner"],
    ["question.nikon-nef48-lease","depends_on","claim.nikon-nef48-rebuild"],
    ["question.nikon-nef48-lease","depends_on","question.nikon-nef48-owner"],
    ["claim.nikon-nef48-late","depends_on","claim.nikon-nef48-ring"],
    ["question.nikon-nef48-lease","depends_on","claim.nikon-nef48-gap"]
  ]
}
```

</details>
