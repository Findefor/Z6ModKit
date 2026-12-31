# Which pixels reach SIDE? · stage 50

<a id="source50"></a>
**Result: the W8-only 12-bit hypothesis is refuted in the tested model.**
The job reads both active W8 planes. Its final W2 stores do **not** use
the resulting pixels when the diagnostic tap is enabled. No independent
12-bit recording resulted. This is not a negative finding about Nikon
silicon. Offline only; Hardware NO-GO. No change to a master, installable
image, camera interaction or clock adjustment.

Keep [stage 49](nikon-movie49.md) intact. Same RAM port, modified preview
21 / job 9, no HDMI, menu On → REC → user STOP → Off, 5→5 SIDE, value
metadata, wait for N+1, private copy, NEF Y and UV, guest FAT. No stock
movie start, AVC, MOV or audio. Do not apply this to [passive
29 / job 6](nikon-fx49.md): its full surface is W3, W2 is 60×34.

<a id="source50-stock"></a>
## Who specifies the surface? [static, emulated]

Runtime hex PCs in unmodified EG modules, base 10020000 (subtract
for ROM file offsets only). Use `check_nikon_producer50.py` on the
verified masters. The intervention selects a profile/graph, **not**
a physical pixel layout. TBB tables distinguish modes 21 and 10
(job 9) from 29 (job 6).

| Boundary | C1.70 | C1.62 |
|---|---|---|
| mode selector / job selector / graph selector | 10315880 / 10264962 / 103D4D20 | 10314F0C / 10264826 / 103D3EF0 |
| graph 21 / MIPU request in these runs | C2BB12DC / C235EF94 | C2BB1130 / C235C354 |
| W8 constructor / gate | 10308690 / 10308894 | 10307E58 / 1030805C |
| Y pitch (wide) / C pitch store | 10308A5E / 10308A18 | 10308226 / 103081E0 |
| Y / C base stores | 10308A2A / 10308A44 | 103081F2 / 1030820C |
| MIPU0 worker / CONFIG handler | 102E7C78 / 102E750E | 102E796C / 102E7202 |
| serializer / pitch store | 102BFBEE / 1036CD9E | 102BF83A / 1036C5A2 |
| START handler / store | 102E7234 / 1036C108 | 102E6F28 / 1036B90C |

**Discriminating ROM control.** Run the entire Thumb constructor
(including initialization and return) in Unicorn on each hashed EG,
with synthetic RAM, family 1, CFG+4=0, +4D4..6=4/1/5, resource 1A,
same backing and ROM dimension table. Only +AC and +46C vary:

| +AC / +46C | bytes +18,+19 | +1A,+1C pitches | +30 minus +2C |
|---|---|---|---|
| 5 / 0 | 1,2 | 3024,3024 | 3,417,120 |
| 1 / 0, 5 / 1, 1 / 1 | 2,0 | 2016,2016 | 2,278,080 |

All 2014×1130. The wide path aligns floor(3×width/2) to 16;
the other aligns width. Changing either gate suffices. Separate
[mode 7 vs 6](nikon-documented-behavior.md#nikon-joined) observations
also distinguish the pitches, **not** a matched N-Log pixel experiment.

In the complete guest, constructor stores, reads and four 104-byte
copies bind request+1AC+68h×i. Check byte owners up to each source
load and after the matching copy. At +26/+28 the serializer explicitly
clears two 16-bit offsets before START (102BFD86/8A or 102BF9D2/D6);
not the pitch or plane bases. Header +368/36C/370/378/384 =
3/0/0/1/2. CONFIG 42190802 takes the first descriptor via +34C,
+1A → serialized +54 → pitch +4C8. START 42190803 has a distinct
dispatch. These dispatch links are static, not a live bus trace.
Snapshots: +404/408/410/42C/E14 = 2/0/0/2/0; +488/+498 pairs
A,B,A,B, A=EDB82C00/EDEC5020, B=EF5A6A00/EF8E8E20.
Both live IIP windows show mode word 09010001 in the targeted jobs.
The model consumes addresses and pitch but does **not** implement a
wide serializer from these controls or a corresponding live unpacker.
The 3/2 stride is consistent with packed data or additional output
space. Neither this constructor nor an alternative full W3 geometry
proves which bits the real device transports. The separate one-shot `full_c` branch is inapplicable to live slots.

<a id="source50-memory"></a>
## Last writer, first consumer [emulated]

First replayed the old observations, without crediting ordinal equality as
a pixel measurement. Ages below are publication → selection, **not** RAW
age. Job in the table is the plugin request, not the graph number.

| boot | FE / develop | IIP / request | bank.row / surface / publication | age ms |
|---|---|---|---|---:|
| 170T → 170Long → trace | 75 / 77 | 1097 / 348 | 0.2 / A / 67 | 295.338760 → 288.186224 → 287.783232 |
| same, nearest match | 76 / 78 | 1098 / 349 | 0.3 / B / 76 | 14.486960 → 7.615136 → 8.014184 |
| 162U → 162Long → trace | 74 / 76 | 1098 / 349 | 0.1 / B / 66 | 254.860512 → 247.594584 → 247.754936 |
| same, first subsequent match | 76 / 78 | 1100 / 351 | 0.3 / B / 76 | 7.664976 → 7.459720 → 7.460456 |

C1.62 also has an equally close earlier match FE72 / develop 74,
IIP 1096 / request 347, 1.3 / B / 72 (8.258872 ms in trace).
Use the independent epochs audit for FIFO endpoints, original
writer PC, sequence, slot, returned wait and last MMIO replacement. A
value surviving descriptor release is not a lease on the pixels.
The RAM model develops tight Y/C in `mipu_host_develop`.
`mipu_stream_planes_out` deduplicates addresses **within** a generation,
not between generations. It fills both distinct pairs again before
selection. RAW/develop/store → IIP: 35,114,272 ns C1.70 and 35,293,496 ns
C1.62. The light 162N100 control reproduces the unexpected FE74 W3
rejection without the extra probes. It is not a firmware-version
invariant or a demonstrated effect of the observer.

Probe window: develop at 36.65–37.03 virtual seconds; two physical ranges,
all CPU store PCs before ROM filtering, translated address, DMA
`address_space_write` result, and actual IIP callbacks. Each selected
writer has exactly 1,695 successful transfers, interleaved Y then C while
C lasts. Same-value overlap counts; a replaced row, unknown CPU mapping,
reset, new RAW, different wait or intervening observed write invalidates
the join. No such overlap in the selected intervals. These probes cannot
exclude uninstrumented direct host writes, alternate address spaces or
prove physical bus coherence. The observer snapshot is **not** an IIP read.

Replay begins before any output trace with registers, units, slot,
tight planes, selected padded RAM, tap generation, and ordered command
reads. Recreate an empty per-job cache. Reissue every dry trace and
all successfully traced outputs in order. Match guest addresses, lengths, read data, output
bytes and internal read/write spans through the end. Stream buffers 0/1
are not read. Access order, not elapsed nanoseconds, separates synchronous
events. No input is chosen by predicted FE.

| W8 plane | last writer active / allocated | fetch calls / summed bytes | unique bytes | nonzero 2D filter support | via 29 |
|---|---:|---:|---:|---:|---:|
| Y | 2,275,820 / 3,417,120 | 46,020 / 3,222,934 | 2,275,820 | 2,273,560 | 2,273,560 |
| UV | 1,137,910 / 1,708,560 | 29,070 / 2,120,172 | 1,137,910 | 1,036,800 | 1,036,800 |

For each row r, active bytes [base+3024r, base+3024r+2014), then
1,010 untouched bytes. **All active bytes, zero padding bytes** read;
not the entire allocation. First/last read events from the first trace
(zero based): Y 927–129041; UV 945–129051 for W3-first; Y 746–128860 and UV 764–128870 for W1-first. Tile halos overlap.
The support masks use actual grid coordinates, bilinear Y (with boundary
fallbacks), nearest chroma and the scaler's nonempty spans back through
the cached image. Y x=[1,2013), all rows. UV byte bounds
[2,2012) across 565 rows, **not** a solid rectangle. 29 uses
2,073,600/1,036,800 intermediate bytes; propagating these spans
back through 2D yields the same support masks as the whole warp. These are potential contributors, not a
claim that an arbitrary perturbation survives rounding. When direct
emission is on, **zero** of those bytes supply the final W2 pixel values.

**Do not generalize W3-first.** On C1.70 FE75/76 and C1.62
FE72/76 the path is as follows. Historical output counts at the
two target frames agree; only the new traces show individual reads.

| output in execution order | guest calls / bytes | actual route |
|---|---:|---|
| 49 W3 | 79,355 / 5,507,546 | W8 → 2D warp → 3D → 14 → 2A → 31 |
| 53 W1 | 14 / 256 | cached 2D → 48 → 35 |
| 54 W2 | 11 / 300 | cached 14 → 29 → 36, then conditional WRITE |
| 55 W4 | 11 / 300 | cached 14 → 2B → 37 |

2D and 14 share 1920×1088 slots 2/3. 54 reads 4,145,280 and
2,071,680 **internal** bytes there and computes slots 6/7
(2,073,600 + 1,036,800 bytes). Its 300 guest bytes are not W8 pixels.
In the recorded arm the final store bypasses slots 6/7. This explains
why the old per-output counter alone could not answer the question.

**Counterexample retained.** In 162N101 FE74 the W3 slot is
C2D02E61, not aligned, explicitly rejected at dry trace. No W3 run.
W1 first: 79,352 calls / 5,507,362 bytes, caching 2D. W2 then reads
17 / 440 guest command bytes, creates 14 via 3D from cached 2D and
writes intermediate slots 4/5 instead of 6/7. Same W8 footprints and
tap behavior. No pointer correction. FE74 also had original +94
clear before copy and changed pointer contents at pop; value endpoints
still match. Not a claim that the original pointer was safe.


<a id="source50-causal"></a>
## Causal replay [emulated]

First replay each measured job unchanged, including all W1/W3/W4
bytes. On FE75 (C1.70), then FE74 (C1.62), freeze the other inputs.
Run separate copies from **before** the first W8 read. Invert bytes in
a 32-row × 32-byte patch in Y (540,960) or alternating positions in UV
(270,960), then a Y padding control (540,2200). Separately flip one
LE12 bit 0 at row 540 pair 480 of each tap component. No perturbation
enters a recording. Re-execute both calls to the sealed guest's actual
Thumb `plane_copy` at D10046B8 with private destination D1800000.
Use a fresh zeroed result and require exact write addresses, lengths
and number of rows; no inherited UV.

| input change | W3 | W1 | 29 | tap W2 → private | ordinary W2 → private |
|---|---:|---:|---:|---:|---:|
| Y | 289 | 961 | 1,024 | 0 → 0 | 1,024 → 1,024 |
| Cb or Cr separately | 162 | 465 | 512 | 0 → 0 | 512 → 512 |
| padding | 0 | 0 | 0 | 0 → 0 | 0 → 0 |
| tap Y, Cb or Cr separately | 0 | 0 | 0 | 1 → 1 | 0 → 0 |

Table: C1.70 changed bytes vs the corresponding baseline, not samples.
C1.62 FE74: W3 absent, W1 identical counts, 29 and ordinary W2 Y
**1,023** before and after copy (not 1,024); other W2 deltas identical.
The recorded branch writes 6,220,800 bytes (2880 × 1080 twice).
Disable the generation-qualified WRITE only in replay: the ordinary
resampler reads another 3,110,400 cached bytes. It writes 1920
bytes of each 2880-byte line, Y 1080 rows, C 540 rows. It does
**not** write black pixels to the holes. Those holes are absent data,
not additional precision. This is the ordinary modeled byte 4:2:0
route; no 12-bit file can be credited to that control.

<a id="source50-loss"></a>
## Where information disappears [emulated]

The isolated public-code control after route computation reproduced
12/12 assertions: 3,413,730 vs zero input bytes and 3,110,400 vs
6,220,800 output bytes (ordinary vs tap). It did **not** measure the
earlier W3 fetch or the scaler. The actual generated translation units
are different; they were rebuilt and checked separately.

For each tested build reproduce the actual RAW and MIPU registers and
all four plane digests, then change a single Bayer quad at a time.
Twelve collisions per build: for each component and bit 0–3 the complete
tight Y **and** UV arrays remain byte-identical while only that bit of
that component changes in the reference tap. The guest store writes
exactly these active arrays. With the same prior padding the whole
pitched source is identical: no writes to the extra 1,010 bytes.
This is a non-injectivity result, not a reconstruction heuristic.

* C1.70 FE75, RAW (row 662, col 1264) 2224 → 2225, unchanged quad
  remainder 2224/2224/2644. Tap Y 3668 → 3669; stored Y/Cb/Cr
  228/141/140 both times.
* C1.62 FE74, (28,1770) 2093 → 2094, remainder 2093/2093/2393.
  Tap Y 3638 → 3639; stored 227/139/140 both times.

For **these pairs**, the pre-clamp Y/Cb/Cr float being tested is
different. The first observed collapse of that component is
`mipu_model_develop` → `clamp8`: scale Y by 255, C by 255 plus 128,
round and saturate to a byte. Do not generalize that to all inputs:
combining the two greens before tone mapping already discards spatial
information, and the ordinary path repeats Y over 2×2. The tap instead
uses RAW sites before that conversion, separate greens per row, model
matrix/tone/gain and 4095 scaling. `direct47` packs two samples into
three bytes, not a shift of the stored bytes.

Opposite horizontal phases 1800/1400 and 1400/1800 (equal pair sums)
give different **pair** responses, not distinct left/right Y.
Every tap Y pair is flat. Top/bottom triplets of the first pair:
(3425,2128,2329)/(3611,2001,2219) vs
(3523,2174,2125)/(3297,2316,2253). Both Cb and Cr can distinguish
adjacent rows. Neither raster size nor code precision proves full
spatial resolution or the Nikon demosaic.

<a id="source50-stop"></a>
## Separate recorder limit [emulated]

Original stage 49 guest unchanged. In its isolated C1.70 Thumb code,
with an outstanding request and 100 completed, the comparison enters
BACKLOG (11), mark 31. Without a pending request it returns. At 98
and 99 it begins a copy. The separate guest variant wraps **only**
the witness index modulo 110 within the existing 0x6F00 bytes.
At 100 it starts row 101. At 110, row 1 is reused; no complete-run
claim after wrap. Real backlog and copy guards remain active.

| boot | STOP s | published = distinct | FE incl. first | unpublished RAW | file bytes | defaults / record |
|---|---:|---:|---|---|---:|---|
| 170N99 light | 39.08 | 99 | 30–128 | 129–131 | 259,760,128 | 0 / 0 |
| 170Long (49) | 39.12 | 100 | 30–129 | 130–132 | 262,381,568 | 0 / 0 |
| 170N101 trace | 39.16 | 101 | 30–130 | 131–133 | 265,003,008 | 0 / 0 |
| 162Long (49) | 39.12 | 100 | 29–128 | 129–131 | 262,160,384 | 0 / 0 |
| 162N100 light | 39.12 | 100 | 29–128 | 129–131 | 262,160,384 | 0 / 0 |
| 162N101 trace | 39.16 | 101 | 29–129 | 130–132 | 264,781,824 | 0 / 0 |

All start at 35.00 s. First post-REC RAW: 35,037,023,496 ns on
C1.70, 35,036,844,272 on C1.62. No skipped or repeated generation
or repeated plane pair **within** the published interval. USER STOP,
no BACKLOG marks. Guest close and both host exits checked separately.
Count all N+3 exposures, not just N successful requests: for the
first trailing RAW, W2 and its wait preceded STOP; for the second
only W2 did, with the wait between STOP and close; for the third,
W2 followed STOP but preceded close, and its wait followed close.
No returned N+1 before STOP for
any of the three. None entered the recording queue. Not a loss
inside NEF. No recovery of these exposures is claimed.

The legacy absolute targets of 34,803,328 / 35,043,328 ns were
not met. This is separate from zero drift vs each boot's FE1.
The 100-image C1.62 pair has the same size, **not** the same file
hash. Comparing the complete C1.62 files at packet boundaries,
only 95 bytes differ: 39 at +12, one at +13 (time), 55 at +52
(age). No payload differences. The observed RAW step inside all
six published intervals is 40,002,224 ns (header 25/1).

Trace vs light with the same ring: C1.70 99/99, C1.62 100/100
common frames match in FE, request, clocks, MIPU registers, profile,
RAW, tight W8 digests, W2 address, read counts and both plane hashes.
Trace vs stage 49 Long: all those fields match in 100/100 **except**
the W2 read counters (95/100 and 89/100 matches respectively).
Thus a changed cache path can coexist with identical published pixels.
Historical T, both U and both Long still pass their respective checks;
R and S retain the STOP-crossing and copy-window failures respectively.

Recordings are diagnostic NLC8, not MOV. Validate every NEF
transaction, private-copy lifetime, packet sequence, Y and UV bytes,
guest open/write/close, directory and complete file. Compare the
independent decoder's planar output with ztools core, including the
first and last packets. Reject truncation, last-packet loss and a
changed length. No host remux. Legacy phase **FAIL** separately;
the pre-button FE1 phase was unchanged throughout each clip.
No inference about real-time throughput.

<a id="source50-next"></a>
## Decision and next measurement

Do **not** invent a W8 packing from the 3/2 pitch ratio, add low bits,
or extend the sequence in search of a different answer. A decisive new
input would be an independently acquired, synchronized pair of real
producer and consumer byte traces for one documented wide job and its
narrow control, including padding and any extra plane, with matched
RAW steps that collide here. Test whether changes beyond the byte image
are written **and read**, and where. That would distinguish packed
samples from padding or a separate channel. No such input is available
here; actual EXPEED 6 capability **UNKNOWN**. No hardware run requested
or attempted.


## Reproduce / provenance

Baseline `78d859051c500bad6602ed90e9e2bf635f870a34` (PR #124).
No dependency change. [movie_nlog](https://github.com/JKWTCN/z7ii-extensions/tree/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog)
(MIT); [ztools core](https://github.com/JKWTCN/ztools/blob/720a777f9ebb571e01cdcd201f71810626ec4195/src-tauri/src/nlc.rs)
as in [stage 48](nikon-nef48.md), not the GUI. Local zdecode
`f07926d6d72f628b229239277dea84cd6880c859bb8a0a3795c7e29b41666c8a`.
[Public QEMU](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
(GPL-2.0-or-later). SHA-256, not interchangeable:

| layer | file | digest |
|---|---|---|
| public | mipu_model.c | `382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72` |
| public | iip_model.c | `66d7c4844ba12ac59b34656c729aae11bb53f262ff8c49187e236c35b06c6541` |
| insertion | nikon_route47_model.py | `c4f99ec87a9c64c4bfd4abfc2e741bc33f374b014efcfed39f2fc84668a68778` |
| insertion | nikon_route47_precision.h | `33557510a2606e787f87d53fdfc4b8d384dad2719f579534e673812d8de00d62` |
| insertion | relink_nikon_port49.py | `de158f17ea899c683ed1b1a48019c6fe654dd9d9712fbeefbd0f670354a39646` |
| insertion | relink_nikon_source50.py | `a2d0e0ea1ca17b283a0aba9d8a34cf3fa47277a81b91aaf14175b52b42f4fe04` |
| insertion | nikon_journal50.py | `32cac3fc36fc89522e5a1b3e299a56eb8a8730ca7b193adb54a328f9870bd1ea` |
| allslots and probe | generated mipu_model.c | `a023891bdf3b660dd1cd73b1e3bd77f71ac0221e62221784f9c163e1bafc3e03` |
| allslots | generated iip_model.c | `8689814b82e463767a39309a2dcaf2e5206f5312ad492da3664e0794bfce71e4` |
| probe | generated iip_model.c | `4b944df4e82faa700dc6c1ea704368faa113115b35e58a543ad5cf4e85dc8c70` |
| allslots rebuild | QEMU | `399df9233357f1682eebe726310935967cce4f55816b3e2df6b2bffe9eee7af1` |
| allslots rebuild | observer | `6cc052ee974a972670af154758f4bdea7bf4f9cd324aec3046a6353bb2ee9733` |
| probe | QEMU | `600b830e5e6e383730a165f4cbe1d8475366fff518808c106b6aca70e866d7f6` |
| probe | observer | `90cdfe76c599f3227f1485ac7f715848fdb322ae1eb2292cd8d8928054c10803` |
| ring guest | C1.70 | `cbe35bc088e7bec6a5437a13cf2be4e2a18bb5310342a41e92c35373c7b924b8` |
| ring guest | C1.62 | `9b6b3f46c0c1b0a27848197f537f5d8b2d631b71ac248f7f4d4e23d64727a98b` |

Both allslots binaries reproduced byte for byte. Historical T had
the **earlier** observation boundary; do not identify it with allslots.
Use [stage 49's recipe](nikon-movie49.md), separate guest generator
`nikon_journal50.py` with VALUE_QUEUE=1, capacity 4, split limit 0.
The private runner differs from `run_nikon_movie49.py` only in the REC
pair: 35.00 then 39.08 / 39.12 / 39.16. Same menu and snapshot times.
For 101 substitute `relink_nikon_source50.py`, retain C50/D50/K50
records and gzip the selected state streams losslessly into the boot
manifest. Monitor snapshot includes the entire padded pair **only**
for the named jobs. No cloning mutable media. Keep full queue, register
and NEF evidence to rule out skipped requests and shifted epochs.
One heavy job at a time; guard on host with `research_storage.py`,
stage source50, 30 GiB reserve, peak 18 GiB ordinary / 20 GiB traced
cold boot, 5 GiB file / 6 GiB combined analysis. Use fresh scratch
and a separate acceptance command for every producer.

Analysis commands **inside** that wrapper (private variables as in
the previous card; independently retained seal of seals.sha, never
infer it from the candidate; use fresh scratch per command):

```sh
python3 scripts/check_nikon_producer50.py "$build" "$master" "$run" "$seal" "$fe"
python3 scripts/check_nikon_precision50.py "$historical" "$master" "$scene" "$upstream" "$Z6_SCRATCH"
python3 scripts/check_nikon_movie49.py "$run" "$master" "$upstream" "$scene" --seal "$seal"
python3 scripts/check_nikon_tail50.py "$run" --build "$build" --expected "$count" --seal "$seal"
python3 scripts/check_nikon_source50.py "$run" "$master" "$upstream" "$scene" "$probe" "$guest" "$Z6_SCRATCH" --seal "$seal"
```

For the two isolated ROM/guest controls import
`check_nikon_producer50.constructor_control(build, master.read_bytes())`
and `check_nikon_tail50.counter_control(original_bytes, ring_bytes)`
(C1.70 T vs C1.70 ring for the second). For precision use 170T FE75 or 162U FE74. Compare RAW, register,
tight Y/C and tap hashes to the corresponding new trace before
transferring a collision. For the last command use the 101-request
runs only. `nikon_replay50.c` includes the measured evaluator with
host-only support probes. Compare the emitted planar stream with
ztools separately. The local state note gives exact host wrappers,
independent seals, negatives and disk accounting. Do not treat
report verification alone as a fresh experiment.


Independent seal pins for the new boots (SHA-256 of seals.sha):

- 170N99 `2823e9356418e1cfc6124f946aa45822dc759d71edf06e933c3f07aeca665629`
- 170N101 `89d7000a158a539e2acd16b6ad2fab15e917ea55932ad8500aef88fda5bbd671`
- 162N100 `02821126797534333f99bbfb5dcc08fd44bfc35071dc2f0e75cb035937135168`
- 162N101 `915007a8e0f65b08a198f6c5638a10f37a8ef913d1bcc4851bb6fb38c3cb56f9`

The ztools comparison uses the decoded planar stream, **not** the
file digest.
Hash the original FAT members before any decoding. Both 101-frame
files are pinned here:

- C1.70 `325ed7a270f1eac4c7d3ab3af28126c3cddd53391ea094dbd5f53bf0c8a945f3`
- C1.62 `79c07ef6a0f0dd52460b56fa813edb4512bcca14ca949e45ed10f2825d33677c`


<details>
<summary>Evidence graph · Selected W8 bytes and SIDE emission</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-source50",
  "label": "Selected W8 bytes and SIDE emission",
  "anchor": "source50",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    }
  },
  "scripts": [
    "scripts/check_nikon_source50.py",
    "scripts/check_nikon_producer50.py",
    "scripts/check_nikon_precision50.py",
    "scripts/check_nikon_tail50.py",
    "scripts/nikon_journal50.py",
    "scripts/relink_nikon_source50.py",
    "scripts/check_nikon_movie49.py",
    "scripts/check_nikon_movie49_epochs.py",
    "scripts/nikon_route47_model.py"
  ],
  "conditions": "Offline modified 21/9 preview, FHD25 without HDMI. Whole constructor controls, bounded memory probe, cache replay on copies, pinned host model collisions, independently decoded NLC8.",
  "limits": "The command path is not a packing specification. No physical bus, arbitrary CPU/DMA coverage, hardware precision, stock movie or legacy absolute-phase PASS.",
  "nodes": [
    {
      "id": "claim.nikon-source50-shape",
      "label": "Stock EG constructor changes both pitches 2016 to 3024 with the gated format selection.",
      "anchor": "source50-stock",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-source50-read",
      "label": "In the targeted jobs W3 or W1 reads every active W8 byte before W2 uses the per-job cache.",
      "anchor": "source50-memory",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-source50-tap",
      "label": "W2 final diagnostic WRITE is pixel-dependent on W8 when the tap is held fixed.",
      "anchor": "source50-causal",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "claim.nikon-source50-loss",
      "label": "The modeled byte planes uniquely determine all four low bits of the diagnostic Y, Cb and Cr codes.",
      "anchor": "source50-loss",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "claim.nikon-source50-tail",
      "label": "Separating the witness limit permits request 101 and a user STOP; the three trailing RAWs have no timely N+1.",
      "anchor": "source50-stop",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "question.nikon-source50-bus",
      "label": "Which physical output encodes the low bits and vertical chroma, if any, for the observed command words?",
      "anchor": "source50-next",
      "evidence": [
        "unverified"
      ],
      "hypothesis": "open"
    }
  ],
  "edges": [
    [
      "exp.nikon-source50",
      "depends_on",
      "exp.nikon-movie49"
    ],
    [
      "claim.nikon-source50-read",
      "depends_on",
      "claim.nikon-source50-shape"
    ],
    [
      "claim.nikon-source50-tap",
      "depends_on",
      "claim.nikon-source50-read"
    ],
    [
      "claim.nikon-source50-loss",
      "depends_on",
      "question.nikon-movie49-independent"
    ],
    [
      "claim.nikon-source50-tail",
      "depends_on",
      "claim.nikon-movie49-long"
    ],
    [
      "question.nikon-source50-bus",
      "depends_on",
      "claim.nikon-source50-loss"
    ]
  ]
}
```

</details>
