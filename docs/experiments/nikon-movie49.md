# movie_nlog on the Z6 II guest · stage 49

<a id="movie49"></a>
**Scope: offline only. Hardware NO-GO.** No device traffic, bootable
image, master edits or SDK installation. This is a RAM-only **port of the
recording core**, not a Z7 II binary, stock Nikon recording or a physical
12-bit finding. The original guest is booted with synthetic devices and
explicit interventions. Keep the [stock FX control](nikon-fx49.md),
[historical two-session control](nikon-lifecycle49.md) and
[stage 48 one-shot](nikon-nef48.md) separate.

<a id="movie49-arm"></a>
## Reference and boundary

- [JKWTCN movie_nlog](https://github.com/JKWTCN/z7ii-extensions/tree/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog),
  MIT. All 31 supplied plugin, SDK and license files compared with Git
  blobs. [Model sources](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
  (GPL-2.0-or-later): five supplied files checked independently.
  No dependencies updated or third-party source bundles added.
- Supplied ARM lab, Unicorn with Apple clang, Rust LLD and a local ELF
  reader. 17 SDK symbols plus compiler helper `__aeabi_llsl`, **not**
  a list of the indirect numeric Nikon calls. 43 expected outcomes,
  two 25-frame synthetic address layouts (28 completions each, job
  34–58), identical 75,161,600-byte streams, SHA-256
  `29bb849e2adc7b053d99e57fe42f4ab11379375f2b3d41fc76c82c49a6f865f3`.
  Artificial services and time, no N-Log or FAT proof. Do not assign
  missing job numbers to old dumps to run this lab.
- A port by changing just the slot base is **refuted**. In the actual
  passive preview 29/6 the FHD SIDE port is **W3**, W2 is 60×34.
  See [native 5→6 vs 5→5 and both banks](nikon-fx49.md).
  The port uses the tested [21/9 preview selector](nikon-route47.md),
  **not** an assumption that graph 6 has this source. In the synthetic
  guest the selector changes +AC from 1 to 5, +46C and output geometry;
  the menu remains a guest RAM extension, not an original menu entry.

<a id="movie49-abi"></a>
## Recording architecture and interventions

Runtime hex addresses, EG base 10020000 per build (subtract for file
offsets of code, never for RAM or MMIO). No Z7 II function addresses.

| Boundary | C1.70 | C1.62 |
| --- | --- | --- |
| Movie dispatch row +7C, original Thumb pointer | C1819614 → 1024736F | C18193B4 → 10247233 |
| Wait call and original target | 1026A3A0 → 1035D3BE | 1026A264 → 1035C466 |
| Enqueue observations | 102CE424, 102CE4D8 | 102CE070, 102CE124 |
| Descriptor copy | 102CD760 | 102CD3AC |
| Job block | C235F334 | C235C6F4 |
| File open/write/close, Thumb pointers | 105C1717 / 105C181B / 105C1749 | 105B7A87 / 105B7B8B / 105B7AB9 |

[Generator](../../scripts/nikon_movie49.py) binds individually hashed
regions at build time. Keep `capture.c` state, slot and signature logic,
stop arbitration, two initial observations and the pending request for
N released by distinct N+1; the `controls.h` REC transition; the
`lossless.h` source checks, packing, sizes and age; `record.h` packet
ring, capture and card steps, split, flush and close. Replace SDK input,
allocation, model-specific setup, wait binding, copy transport, NEF and
filesystem primitives. No rebasing of signatures or exclusion of the
first bad frame. The plugin handles a manual 00 01 event rather than
entering the MOV path. No HDMI, AVC, MOV, pre-roll or host assembly.
Off restores the old dispatch pointer. Separate indication of software
states (white/ready, red/record, amber/transition or fault) from **visible
icons**: no Z7 II SDK status-row renderer was ported.

The Z7 II `process()`/`submit()` gates are **not** carried over
unchanged. Slot submissions here are recorded at returned wait, not
independently at submission. The old six-slot preview signature array
is zero-initialized, not a populated baseline. The port logs stability
(saturated at 24 in both two-session tests) but does not implement the
SDK's 24-count and eight-wait admission guards. Instead the verifier
requires eight complete valid pre-arm waits, the first RAW bracketing
both independent command clocks, and verifies each copy against actual
planes and the model. This is post-run evidence, not equivalent to
preventing stale input at runtime. Each two-plane copy must start before USER
stop; terminal callback state is checked after the last file.

**Why change the queues?** [SIDE](nikon-side49.md) and
[W8](nikon-w849.md) show that numeric address equality can conceal a
release while the descriptor pointer remains queued. The
[synthetic adapter](../../scripts/nikon_value49.c) captures **104 bytes of
metadata**, not pixels, by value at the observed enqueue boundary.
One four-entry FIFO per path; compare producer depth, sequence and key.
Native enqueue/pop and frees still execute. A direct fill with no queued
value remains native and is counted separately. Do not correct a bad
address, hold allocations, or put synthetic images into the queue.
This changes which descriptor epoch is consumed; it is **not** a fix
proven on hardware or a proof of original buffer ownership.

A completed original wait supplies work+0C, frame+8 job sequence,
selected IIP tick, Y, W8 and configuration. Separate from FE, packet
number and factory ordinal. The [21/9 model](../../scripts/nikon_route47_model.py)
requires a 2014×1130 pre-quantization MIPU input, 12 bits, and a
1920×1080 crop at (46,24), **not** a scaled or widened byte surface.
Y pairs repeat horizontally. W2 writes two 2880×1080 byte planes,
UV−Y=33B900 hex. The precision model can produce them without
reading the selected W8 planes. Neither a plausible W8 nor a current
address proves a lease or a read.

<a id="movie49-clock"></a>
## Discriminating controls · C1.70

Two otherwise matched cold runs with four manual REC edges at
35.40, 35.96, 36.80, 38.55 s. Both exit 0/0. Neither opens a file.

- **P / NO_WAIT**: treating the wait mask as an all-bits completion test
  refused all four attempts. All 137 samples: observed 20800000,
  mask 80800000, result 1. The [stock fence](nikon-fence.md)
  clears 00800000. Require exactly that bit **within the mask**, no
  error bit, and successful return. Do not confuse a button with a start.
- **Q / CHANGED**: changing only this predicate exposes a real ordering
  problem. At the first selector poll after REC, wait 35 described IIP
  1061 but hardware-model register 44 already reported 1062. No pointer
  substitution or relaxation. This refutes polling as an atomic handoff.
  Take a private copy **at the returned wait** for N+1, then hand that
  request to the separate selector worker for coding and I/O. CPU copy
  with cache clean, not a claim about physical DMA. No future image:
  archive N with its original number, timestamp and signatures.

- **R / STOP crossing**: one actual write, but STOP arrived between the
  two NEF submissions and file open. The old service left the private
  request armed and re-entered the terminal path. The byte stream and
  FAT survive; **do not** accept the UI count (zero), overwritten end
  stamp or restart. The fixed path accounts for the consumed request
  once even on USER, releases the pending flag and finishes the part.
- **S / copy window**: same keys, now including the upstream SIDE-only
  cadence adaptation below. The STOP crossing drains one written packet
  and releases it. Second attempt: wait 75 → IIP 1098, 36.939256 s;
  the next IIP at 36.952242296 s occurs **between** the Y and UV copy
  boundaries. CHANGED, no second file. Wait 76 sees 1100, not 1099.
  The fourth edge now requests a new start, not a stop; BACKLOG.
  Keep both refusals. The distinguishing next change is an unrolled
  scalar copy in RAM (ten words × eight transfers per 320-byte
  group), retaining all clock, source, successor, signature and bank
  checks. No change to virtual time or the input signal.

<a id="movie49-list"></a>
## SIDE cadence

P and Q give five consecutive-slot aliases at FE29, 53, 77, 101
and 125. R also shows these alias positions. The `5→6` list
predicate is not the lifetime failure: even good descriptors can be
peeked rather than rotated. Adapt the upstream `side_cadence`
decision at the **observed** SIDE caller 10266A32 / 102668F6.
On each master the preceding LDRB loads +D4 and the BL reaches the
[original builder](nikon-fx49.md#fx49-list). Check the work mode,
configuration, count, pool, and both live table entries, then call
that same builder with target 5 for SIDE only. No edit to the
template, +D4, sensor or BODY. Expect 5→2 and 5→5, both factor 1.
The initial pre-fill can still show foreign Y bases. Report them,
not an assertion that the entire cold boot is a valid clip.

<a id="movie49-controls"></a>
## Capacity, split and audio are separate controls

Additional small ARM experiment with synthetic services: upstream
zero/one available output buffers → BACKLOG and FLUSH, no open;
two open. Five 4096-byte test blocks, 393216-byte audio reservation:
a 405504-byte part cap yields 2/2/1, one more byte yields 3/2, no cap
yields 5. All parts closed. Isolated R adapter functions at capacity
three reproduce 2/2/1, at one fail before open. Not a real allocator
or a multi-file throughput result. The upstream mock copied one
NLA1 block (1920 stereo pairs, 48 kHz, s16, 7680 matching bytes),
not a continuous stream. **PCM on the port is BLOCKED**, not silence
counted as success. The QEMU profiles use a fixed four-packet pool,
no split and no audio. The wait worker and selector cooperate, not
the SDK's independent RTOS tasks.

<a id="movie49-results"></a>
## Cold results · separate files

**Test definition.** One frame on first REC, then a separate 25
after closing. Same RAM module and chart in each lane. Movie at 20 s,
cancel, re-enter and OK On (30.4), back to live view, REC at
35.40/35.56 and 36.80/37.92 s, menu OK Off at 42.5. Capture both key
edges and guest dispatch, not a host start flag. Compare the first
RAW after the independent key-down **and** the first after the guest
event with the first published image. Keep the two preparation waits,
the held request awaiting a successor and the STOP boundary explicit;
never stitch, trim, or infer job numbers from output count.
Only the requested window is claimed, not every RAW up to button-up.
The hold adds one generation of latency; 25 packets are one second
of image content, not a one-second button hold.

T (C1.70) measured 1+25 and two clean closes. The old stage 48
address-space monitor ended at D2700000 and saw **16/52** coded
stores. All 52 encoder write callbacks and payloads matched the
files, but the independent DMA result outside slot zero was **BLOCKED**.
U extends only that observation to D3C00000 to cover four packet
buffers. No guest changes, replacement images, clock changes or
repaired rows. Read all NLC8 packets directly from FAT32, with an
external count per clip, two IRQ-121 terminal callbacks and complete
input and output hashes per packet. Require the exact Y/UV boundaries
and no overlapping store before the private copy ends. Compare both
decoders against an independent reconstruction from RAW and the
observed N-Log registers; exercise the four low bits of Y, Cb and Cr
and the 1080-row chroma path. No inference of physical sample depth.

| Build / run | Manual session | FE | IIP | Guest job | Bytes | NLC8 result |
| --- | ---: | --- | --- | --- | ---: | --- |
| C1.70 T + cold repeat U | 1 | 40 | 1062 | 313 | 2,625,536 | 1/1 |
| C1.70 T + cold repeat U | 2 | 75–99 | 1097–1121 | 348–372 | 65,617,920 | 25/25 |
| C1.62 U | 1 | 39 | 1063 | 314 | 2,621,440 | 1/1 |
| C1.62 U | 2 | 74–98 | 1098–1122 | 349–373 | 65,560,576 | 25/25 |

**U repeat / validation.** All **52/52** NEF output stores, both
builds. C1.70 T and U match byte-for-byte across the **entire card**,
UI, wait history, menu receipt and exposure witnesses. Neither is
a second session in the other. The 25-frame NLC8 hashes are
`598b977173d3a634df12be54419109a0b150e65a728361f2607cc39a184f7960`
(C1.70) and
`5f81cf5d3107cafac13960071644c221c5e03055cb4cbecf29394c3f1be7831d`
(C1.62). ztools core and the independent decoder match all planar
samples; FFV1 round trips match too. Four low bits exercised on
each component; not a claim of 12 independent bits at every pixel.
Copy duration 6.779–7.116 / 6.799–7.018 ms for the 25-frame clips,
packet ages 61–64 / 60–63 ms. Guest USER termination, not a clamp
at the expected packet count. Both host processes exit 0 per run.

There were **4 and 28 RAW events** between guest REC and USER STOP.
The last three in each are not published: C1.70 FE41–43 and 100–102;
C1.62 FE40–42 and 99–101. These are trailing generations, not gaps
inside the requested 1/25. Do not equate this with a lossless drain
through the stop edge.

**Clock qualification.** Distinguish the new recording result from
the [old absolute phase contract](nikon-nef48.md#nef48-replay).
All 140 C1.70 / 139 C1.62 RAW intervals here are 40,002,224 ns;
39,989,168 ns is also permitted but not observed. FE, IIP and work
numbers are consecutive.
On C1.70 the FE1 launch phase in S predicted 35,114,272 ns in T.
On C1.62 U it is 35,293,496 ns. All images must match the independent
pre-button FE1 phase exactly. The old 34,803,328 / 35,043,328 ns tests
are **FAIL** on these boots, so legacy strict stays false. Neither
retime the source nor update the stage 47/48 reference. Elapsed time
is virtual, not evidence of physical card bandwidth.

**Warmup:** 4th–6th returned waits have foreign Y bases before
recording. C1.62 U also rejects FE5 (W8 zero), despite a successful
wait. Count the rejection separately and require actual complete
outputs through the pre-arm bank rotation and recording. No dropping
of a rejected or slow frame inside a clip. Check terminal events and
host exit separately; 39 more waits per T or U after last close
are not video.

<a id="movie49-ownership"></a>
## W8 is not the picture proof

For both 25-packet files all 25 selected W8 values pass alignment
and match a current VF address (longest run 25). W2 remains intact
through the two-plane private copy 25/25. The W8 publication ordinal
equals FE only **6/25** (longest one) in each; stale register epochs
can refer to currently populated memory. On T FE75, W8 publication
67 is already 295.339 ms old. Check the last store even on same-value
replacements. The call endpoints agree across 140/140 W8 assignments
per boot, despite original +94 clear before the callback in 68/140;
66 of these on C1.70 and 65 on C1.62 changed by pop. Among the 25,
13 and 12 respectively are copied before the observed clear (at most
two in succession in either run). No direct spy on
FIFO loads. The pre-clear endpoint is not a continuous pixel lease.
**Lease unknown**, not 25. **Zero full W8 pair reads established**
(longest zero): all IIP read bytes for that output together are fewer
than one W8 luma plane. Actual 12-bit samples are proved at W2 for
the diagnostic tap only. No claim of sensor fidelity or native REC.

<a id="movie49-long"></a>
## Cold first-REC test · no previous recording

**Prediction:** if preserving the descriptor epoch and returning
synchronously from the actual wait are sufficient in this model,
the first request can span many bank rotations, without the
allocation history of a preceding recording. Same guest, input,
four slots and observation. Start 35.000, stop 39.120 s, read back
at 45.410, exit at 46. The witness capacity is 100; reaching it
does **not** close the clip. A 101st request before STOP would be
BACKLOG. Require a manual stop and all 100 writes, not the best
25 inside this window. One file, no earlier REC in this boot.

| Build | FE | IIP | Guest job | File bytes | Whole NEF pairs | Unpublished tail |
| --- | --- | --- | --- | ---: | ---: | --- |
| C1.70 | 30–129 | 1052–1151 | 303–402 | 262,381,568 | 100/100 | FE130–132 |
| C1.62 | 29–128 | 1053–1152 | 304–403 | 262,160,384 | 100/100 | FE129–131 |

C1.70: button 35.000477, first RAW 35.037023496, 100th write
accounted at 39.117574, USER 39.121406, close 39.15845 s. The
stability counter is **20**, not 24, at this earlier button. The
pre-arm rotation is valid. Two hundred NEF results and 200 matching
stores. W8 publication ordinal equals FE 25/100 (longest 1); pre-clear
endpoint 50/100 (longest 2). SHA-256
`f6624211d1b53e00f11eb616c453649dfe5f091ae08382a58513deb512bf8332`.

C1.62: button 35.000376, first RAW 35.036844272, 100th write
accounted at 39.117599, USER 39.121205, close 39.15855 s. Stability
counter **19**. Same ordinal and pre-clear counts, all 200 output
stores. SHA-256
`ad960c280ec71b392d080f3dc840384dd0c4125aa0d44ab6d945d474e57cb0b0`.

All 100 are consecutive and distinct in each file from the first
post-key **and** post-dispatch RAW. Four seconds of nominal 25p
video per file. **Not all** 103 RAWs between the edges are saved.
No packet splice, future source, AVC or MOV. Per file, eligible W8,
current VF address match and W2 intact: 100 each (longest 100).
Full W8 reads established: 0 (longest 0); continuous lease unknown.
The phase is unchanged from the corresponding U boot, so still **FAIL**
under the legacy absolute criterion. Both host exits 0 for each build.
For all 26 overlapping generations of U and this run per build, both
W2 planes, job number and compressed payload agree. This separates
the 25-frame result from dependence on the first clip. It does not
isolate the effects of the queue, cadence and recorder changes.

<a id="movie49-ab"></a>
## Cross-check against the supplied ARM recorder

**Derived replay, not an additional capture.** For the second REC in
each U run, start at the wait immediately following dispatch. Take
all 28 real completions including the first two and the final held
one. Join wait to tick, observed job, slot, develop, FE and both plane
digests. Reconstitute packed W2 in scratch from each RAW and the
register snapshot using the [independent reference](../../scripts/check_nikon_route47_samples.py).
Require a match to **both** original W2 hashes for each event. No
substituted job, calculated slot order or interpolated input.
Pass the supplied `replay.samples` reader the actual FE, IIP, job,
Y and UV bases, packed pair file and pair SHA-256. Run the supplied
`run.clip` with `z6_fixture`, capacity four, not the camera ABI.

| Lane | Input FE | Output jobs | Pending | SHA-256 of concatenated NEF streams (Y then UV per packet) |
| --- | --- | --- | --- | --- |
| C1.70 | 73–100 | 348–372 | 373 | `cd8227765c5e80777887ec47e7c49ad26e0b237fe9fd8f52788dfbbe57f9a812` |
| C1.62 | 72–99 | 349–373 | 374 | `26c838503c5c93728c9a9040f482738e198cd3eaa8236c916bdfe2ce8ce3eb97` |

For each build, **50/50 compressed streams** match the original
FAT file byte-for-byte, as do job IDs, sparse signatures and padding.
The only different header words (zero based) are **3 and 13**:
timestamp and age. Compare entire packets, allowing differences only
in timing fields 3, 11, 12 and 13. Mock services and the shared NEF
model make this evidence of port compatibility, not independent
hardware verification.

## Remaining distinction

The emulated CPU runs the original menu engine, button dispatcher, wait, queue functions, NEF
driver/IRQ and filesystem code. The unconnected profile
override, additional dispatch entry, value queue, SIDE choice, private
copy timing, fixed buffers and recorder are **guest interventions**.
The camera peripherals, synthetic scene, precision transform, NEF
compression and card medium are **models**. Next discriminating test:
before an extended capture, identify the actual wide W8 bytes and
consumer at the selected epoch and compare them with the current
pre-quantization W2 reference. A field value alone is not that test.
Also unresolved: direct graph 6, real allocator capacity, task races,
SDK icons, continuous PCM, optical quality, physical codec and media.

<a id="movie49-replay"></a>
## Reproduce / falsify

Use the [storage guard](../research-storage.md) on the host. One
heavy process tree at a time; cold run **18 GiB** (3 container,
4 device files including retained FAT, 4 VM/COW, 3 synthetic boot
material, 2 instrumentation/packets, 2 margin) in addition to the
30 GiB floor. Full mode is justified by unfilterable register,
queue and CPU publication events. Host analyses 5 GiB. Never
write to an existing reference, publish the inputs or install a
guest module on hardware.

1. For a fresh synthetic reproduction use the private pinned stage 48
   build inputs. Compile [the queue/wait shim](../../scripts/nikon_value49.c)
   separately with Apple clang, `-target arm-none-eabi -mcpu=cortex-a7
   -mthumb -mfloat-abi=soft -ffreestanding -fno-builtin -fno-unwind-tables
   -fno-stack-protector -Wall -Wextra -Werror -Oz -DLANE=170
   -DZ6_SYNTHETIC_49`. Link via arm-none-eabi-ld and
   [its memory map](../../scripts/nikon_value49.ld); objcopy -O binary.
   Repeat with LANE=162 for the pinned control shim. Inside the
   network-disabled build container place the two private intermediate
   files at `/lab/cadence/{170,162}.bin`. Relink
   [just this lab machine](../../scripts/relink_nikon_port49.py),
   based on the [two-signal observer](../../scripts/relink_nikon_lifecycle49.py).
2. In scratch only, `python3 scripts/nikon_movie49.py "$PLUGIN" >port.c`
   against the pinned MIT source folder. Same target and flags as above,
   plus `-Wno-unused-variable -DNEF48_SYNTHETIC_GUEST -DVALUE_QUEUE=1
   -DCAPACITY=4 -DSPLIT_LIMIT=0`, [guest map](../../scripts/nikon_movie49.ld).
   Use only the private, isolated lab's RAM input, with matching build.
3. [Guest schedule](../../scripts/run_nikon_movie49.py) in the existing
   stage 46 harness, LAB_FIXTURE=LAB_OWNER=LAB_BARS=LAB_BYTES=1,
   LAB_QMP_BARRIER=1, LAB_SESSION43=M0, LAB_UI45=On, LAB_STREAM=wire,
   LAB_LANE=170 or 162. Set LAB_LONG49=1 only for the separate
   single-REC run. Use `--arm sham --tone nlog --observer rec
   --depth 10 --schedule after_wide --end-at 46` (depth is a harness
   setting, **not** a bit-depth measurement). Supply private master,
   observer, RAM payload and QEMU as read-only inputs. Record 45.41 s
   RAM snapshots and both process exits. As in 48 coalesce only adjacent
   N48 dma operations of identical time/status, never across an event.
   Also retain P49/ABI49, FC …49, T/G/L/U/I49 and CARD49 events,
   panel receipts and PPM at 30300/30900/42900 ms. No full pixel dumps.
4. Bind an **independent** SHA-256 for the seal manifest of points.log,
   witness.bin, receipt.bin, inputs.sha, boot.sha and recipe, in that
   order. Boot hashes bind fixture, DDC, run, completion, UI, card and
   screens. Use the actual model sources and original chart. The
   [checker](../../scripts/check_nikon_movie49.py) expects positional
   arguments `folder master model scene --seal DIGEST`; its
   [publication companion](../../scripts/check_nikon_movie49_epochs.py)
   consumes `folder --build C1.70 --seal DIGEST` (or C1.62). An external
   seal is not a substitute for checking inputs. The movie checker
   also calls the companion and requires no unmatched waits or gaps,
   complete endpoint matches, and a known clear order for each packet. Negative tests cover
   wrong ACK, counter, work pointer, pass-through EOC, packet slot,
   late copy, short write, foreign job and complete last-packet loss.
   Recover each FAT member as-is. Independently decode via the same
   [ztools core](nikon-nef48.md) and compare the entire planar digest;
   verify the optional FFV1 round trip against that digest.

Build pins: all-slot monitor `399df9233357f1682eebe726310935967cce4f55816b3e2df6b2bffe9eee7af1`,
observer `6cc052ee974a972670af154758f4bdea7bf4f9cd324aec3046a6353bb2ee9733`.
Build-specific shims, guest and observed RAM module hashes are in the
relinker and checker. No Z7 II addresses are run in a Z6 II session.

Seal manifest digests (SHA-256), for checks of the local originals:

- 170T `591ddfeac793ab0a626213b6e1eff638261bfe1f06f9e581bf23828bd8681530`
- 170U `938b24d734b49ea9ea684ae0f74144edf1d34eb14e059854c9354690d7d14045`
- 162U `465446df98a9789a3b41068d29a7fdff10fbd3b4d0b2a6469004650533cb7bf6`
- 170Long `7a8e5d72ac6103c6da796dd8389d998ceb6176322aab54855a9ff077f64e8892`
- 162Long `f38fd1a7c7d9b5cc2a77b4f6a1dda1260b45673d018810b734037577b33fb9d4`

<details>
<summary>Evidence graph · Guest movie_nlog core, returned work and NLC8 publication</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-movie49",
  "label": "Guest movie_nlog core, returned work and NLC8 publication",
  "anchor": "movie49",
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
    "scripts/nikon_movie49.py",
    "scripts/relink_nikon_plugin49.py",
    "scripts/relink_nikon_port49.py",
    "scripts/run_nikon_movie49.py",
    "scripts/check_nikon_movie49.py",
    "scripts/check_nikon_movie49_epochs.py",
    "scripts/check_nikon_nlc48.py",
    "scripts/check_nikon_nef48.py",
    "scripts/check_nikon_route47_direct.py",
    "scripts/check_nikon_route47_samples.py"
  ],
  "conditions": "Offline mode 21/job 9 synthetic FHD25. Guest menu and manual REC; private copies, two original NEF submissions, guest FAT, independent decoders.",
  "limits": "Model W2 from prequantization, no physical bit depth, W8 lease, SDK UI overlay, audio, throughput or stock internal N-Log claim. Absolute legacy phase differs.",
  "nodes": [
    {
      "id": "claim.nikon-movie49-arm",
      "label": "On the 28 measured completions for the second U session, the ARM reference reproduces both compressed streams in all 25 packets.",
      "anchor": "movie49-ab",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-movie49-tail",
      "label": "All RAWs reaching the preview before the stop dispatch are published.",
      "anchor": "movie49-results",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "claim.nikon-movie49-list",
      "label": "The preview-specific adapter invokes the native SIDE 5 to 5 list and leaves BODY 5 to 2.",
      "anchor": "movie49-list",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-movie49-file",
      "label": "Manual REC can close a one-image file and then a separate 25-unique-image NLC8, each from its first post-button RAW.",
      "anchor": "movie49-results",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-movie49-phase",
      "label": "The port keeps the exact historical absolute RAW-to-IIP launch phase.",
      "anchor": "movie49-results",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "claim.nikon-movie49-read",
      "label": "A matching W8 address in this recording establishes a complete pair fetch through the W2 evaluator.",
      "anchor": "movie49-ownership",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "question.nikon-movie49-independent",
      "label": "Can the SIDE pictures be bound to real W8 plane reads instead of the model tap?",
      "anchor": "movie49-ownership",
      "evidence": [
        "unverified"
      ],
      "hypothesis": "open"
    },
    {
      "id": "claim.nikon-movie49-long",
      "label": "The first manual session can independently publish 100 consecutive pictures from the first RAW.",
      "anchor": "movie49-long",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    }
  ],
  "edges": [
    [
      "exp.nikon-movie49",
      "depends_on",
      "exp.nikon-fx49"
    ],
    [
      "exp.nikon-movie49",
      "depends_on",
      "exp.nikon-menu45"
    ],
    [
      "exp.nikon-movie49",
      "depends_on",
      "exp.nikon-nef48"
    ],
    [
      "exp.nikon-movie49",
      "depends_on",
      "exp.nikon-side49"
    ],
    [
      "exp.nikon-movie49",
      "depends_on",
      "exp.nikon-w849"
    ],
    [
      "claim.nikon-movie49-file",
      "depends_on",
      "claim.nikon-movie49-list"
    ],
    [
      "claim.nikon-movie49-arm",
      "depends_on",
      "claim.nikon-movie49-file"
    ],
    [
      "claim.nikon-movie49-long",
      "depends_on",
      "claim.nikon-movie49-list"
    ],
    [
      "question.nikon-movie49-independent",
      "depends_on",
      "claim.nikon-movie49-read"
    ]
  ]
}
```

</details>
