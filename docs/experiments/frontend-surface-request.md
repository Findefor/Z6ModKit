# A primary-pool surface is an output of frontend channel 2

<a id="frontend-surface-request"></a>

**C1.62 PASS; C1.70 PASS** for the native output request, enable and no-launch
control. The guest programs four destinations **before** it issues the
descriptor to a frame. The software configures a stream, not one IIP job per
descriptor. The [7 December follow-up](#preview-writer) identifies a software
model that fills the slot, but no matching completion of that write.

## Prediction and method

If the primary pool feeds frontend output 2, the stock decoder should read
the four registered bases, replace sentinel values in the output registers,
then enable the output. If reservation or a positive batch count requires
that launch, omitting only the output command should prevent them. The
alternative is that the software can admit a frame and count work without
new pixels. Test one normal configuration and one otherwise identical
mask-zero control per master; do not inject device status or completion.

Base `fb86cc6`; [reproducer](../../scripts/check_surface_producer.py),
[paired trace](frontend-surface-trace.json), [extraction provenance](mipu-avc-frame-identity.md#inputs-and-method).
ARM little-endian Thumb code on arm64 macOS; Unicorn 2.1.4, Capstone 5.0.9.
Addresses below are runtime addresses: for EG instructions only, subtract
`0x10020000` to obtain the module file offset. RAM and MMIO are not file offsets.

| Build | Verified input | EG master SHA-256 |
| --- | --- | --- |
| C1.62 | Retail `Z6_2_0162.bin`, SHA-256 `cb0bef25b66a1cdc8a055897240d292fb4865ca432bac991aa3d777d7a6d0328`; extract `eg1850_mas_0162a` in memory. | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |
| C1.70 | Extracted `eg1850_mas_01700` from C1.70. | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |

<a id="frontend-output"></a>

## Executed: object, range and output request

1. The [original initializer](pool-origin.md#pool-registration) starts with
   empty lists. Each 56-byte descriptor has a pointer at `+4` to a separate
   eight-byte base/capacity pair, a slot number at `+8`, the raw base at
   `+0x0C`, and one 20-byte shape at `+0x24`. The shape's tag is 2;
   descriptor offsets `+0x26/+0x28/+0x2A` give byte pitch/width/height
   2272/1514/1006. The constructor writes a 512-byte-aligned base at
   `+0x34`; the three words at `+0x18..+0x20` retain the heap sentinel,
   not plane pointers. The first descriptor is `0x300009D8`; its pair at
   `0x30000A10` describes `0x50000000` with capacity `0x0188DC00`.
2. Bit 9 (`0x200`) of the ordinary command mask selects
   `command_table+0x1C → parameters`. The guest reads
   `parameters+0x18 → descriptor → shape` for geometry. The fixture
   chooses this reference; it does **not** supply the four destination
   words. The collector reads `+0x0C` on all four live pool members and
   builds `config+0x24..+0x30`. The emitter writes the same four numbers
   to `0x20069A50/54/58/5C`: `50000000/5188DC00/5311B800/549A9400` (hex).
   The CPU and device-register addresses are numerically identical here;
   these aligned inputs do not establish an address translation for other modes.
3. For this shape the guest writes format value 6, width and height in
   the high halfwords of `0x20069518/1C`, and pitch to `0x20069A08`.
   Packed-12 row arithmetic is consistent: 2271 active bytes rounded to
   2272. The configured row span for the first slot is
   **[0x50000000, 0x5022E040)**, not its entire allocation, and not a
   measured write footprint. Neither Y/C planes nor a CFA are established.
   The second register bank (`0x20069A60..6C`) receives zeros; this is
   not the mirrored-bank qualification in xioi's `rv_preview_read_slots`
   ([pinned RAW comparison and source](mipu-tone-bank-pixels.md)).
4. With all eight address-register stores finished, the original code writes
   `2` to `0x2006952C`, then `0x80/0x80/0x200` to
   `0x20068100/0x20068104/0x20068008`. This is the tested output-enable
   sequence. At that point `frame+0x68` is still zero and four
   descriptors are ready at `pool+0x50`. The subsequent stock assignment
   selects the first, stores it at `frame+0x68`, and reserves it by its
   `+0x34` key in `pool+0x30`. No CPU access to the backing occurred in
   the monitored configuration and assignment windows.

| Executed landmark (runtime PC unless marked RAM) | C1.62 | C1.70 |
| --- | --- | --- |
| Ordinary decoder / bit-9 test / call | `1023A91E / 1023AA94 / 1023AAA0` | `1023A9DE / 1023AB54 / 1023AB60` |
| Request handler / geometry load | `1023C596 / 102396D0` | `1023C656 / 10239790` |
| First raw-base read / call to emitter / config RAM | `1023823C / 10239828 / C269DE04` | `102382FC / 102398E8 / C26A0AC4` |
| First destination store / output-enable store | `102092C4 / 10209152` | `102092C8 / 10209156` |
| Three activation stores, in execution order | `1020AB26 / 1020AB1E / 1020AAFA` | `1020AB2A / 1020AB22 / 1020AAFE` |
| Assignment to frame / read of reservation key | `1023B9C0 / 1023B9D2` | `1023BA80 / 1023BA92` |

<a id="frontend-batch"></a>

## Control and origin of the batch notice

| Observed on both builds | Mask 0x200 | Mask 0 (same decoder, pool and frame flags) |
| --- | --- | --- |
| Four destination addresses / output-enable stores | Programmed / executed | Untouched sentinel / no enable |
| Status mask at `0x200682A0` | `7 → 0x0C000007` | Common write `7` only |
| Ready entries at the end of the command | Four | None; the normal getter refills on demand |
| Issued descriptor; available/reserved after assignment | `0x300009D8`; 3/1 | Same descriptor; 3/1 |
| Native work record `+0x310`; expected/received notices | Same issued pointer; **1/0** | Same issued pointer; **1/0** |

The pointer and count are not completion evidence. Other list counts are
not identical; the trace preserves them. In both runs the normal software
admission decoder receives event `0x041A0008` with this frame in its envelope.
It appends the frame to a separate work list. The stock collector sets
phase 3 and stores the **list length** at `state+0xA8` before it pops the
frame. The native count store is `0x103187D6 / 0x1031914A` (C1.62 / C1.70).
The load at `0x103188CC / 0x10319240` reads `frame+0x68`; the next
instruction stores it to `record+0x310`. Separately, `frame+0x70` goes
to `record+0x360`. The [previous two-notice run](pool-origin.md#pool-return)
supplied expectation 2. It tested the equality threshold, not a requirement
for two exposures or two hardware completions. A one-element list natively
produces expectation 1 here; the no-launch control does so as well.

**Record-bearing notification versus anonymous return.** In an isolated
sender window the original instructions select event `0x041B0003` and pass
the work record in R1. Its static predecessor checks two non-null operands,
clears mask `4` in `record+0x2B0` and calls a record helper; none is a read
of frontend DMA status. In this window the indirect callback cell
(`0xC186486C / 0xC1864CE4`) is zero, as in its scatter initializer. We
stop **before** the indirect call (`0x103D0B46 / 0x103D1976`). Independently
entering the software decoder with those arguments reaches the case at
`0x1031E01A / 0x1031E98E`; it does not dispatch the counted receiver in this
experiment. These windows are not a recorded notification delivery.

Static downstream code uses work-record state and, on the applicable path
with a nonzero expectation, submits the counted callback with zero arguments
(`0x1031E0D4 / 0x1031EA48`). In the separate pool replay, that receiver
increments `state+0xAC`; only phase 3 and equality with `+0xA8` release
the reserved group (`pool+0x30 → +0x10`). This explains the software
retention gate. Neither this gate nor the work-record pointer identifies
which frontend slot was filled.

<a id="frontend-boundary"></a>

## Boundary of the 6 December register-only run

The command genuinely arms a status route. The stock setter installs the
Thumb callback for selector `0x200` in RAM `0xC18067E8` (entry
`0x10239068 / 0x10239128`). With the original driver table present,
the command adds bits 26/27 in the status mask and its RAM shadow;
`0x200682B0`, the **status** register, stays zero. No device IRQ is raised
or handled in this experiment.

Static on both masters: the event-`0x41072803` service reads
`0x200682B0` at `0x1020A8AA / 0x1020A8AE`, and `0x200682D0` separately.
It masks these words and passes the masked event block to the selector
dispatcher. For selector bit 9 the indirect call is at
`0x1020A4D2 / 0x1020A4D6`; the callback tests `event+0x14 & 0x0C000000`
at `0x102390DC / 0x1023919C`. The [independent callback replay](mipu-tone-bank-pixels.md)
showed reads of output 2/3 status into stack temporaries, not the identity
of an exposure. Do not equate this status read with software `0x041B0003`.
The [QEMU MIPU callback](mipu-callback-order.md) can raise an IRQ without
writing on a later tick; its timed plane writes belong to a different
modeled device, not this frontend capture.

| Level | Both builds in the register-only run (see follow-up below) |
| --- | --- |
| 1. Native request sets destination and launches processing | **Supported** for programming/enabling a four-slot frontend output, not a job dedicated to one frame. |
| 2. Device model writes new pixels for that request | **BLOCKED**: frontend MMIO is RAM-backed; no sensor input, device DMA, slot progress or timed status transition. |
| 3. Guest handles completion attributable to that write | **BLOCKED**: status mask and callback installed, not a generated status, guest IRQ, or completed request. |
| 4. Result tied to a particular input image | **Open**: frame and slot pointers track software objects only. |
| 5. Input tied to a physical exposure | **Open**: no hardware observation. |

**Discriminator proposed on 6 December (tested below):** an offline frontend-device trace or model
that consumes the configured base/pitch and records a distinct payload
write, slot selection and subsequent status transition. Compare the same
no-launch case, then follow guest entry and the selected slot to the actual
consumer. No IRQ, pixel or success value was synthesized here. The
[previous IIP/active-record windows](../RESEARCH.md#who-supplies-the-4k-frame-planes)
use different objects: neither `frame+0xA8` nor the snapshot/clear/replacement
at `job_input+0x738` has been identified with the primary descriptor.
`0x42193081` is the IIP frame request; `0x42193084` is a control request.
Neither is shown writing this output. No AVC read, MOV, or camera behavior follows.

## Fixture inputs and replay

| Supplied input | Why; what it cannot establish |
| --- | --- |
| Mode 0, manager catalog/base, host heap and uncontended locks | Lets native registration allocate descriptors and initialize the lists. The supplied addresses and timing are not camera observations. |
| Command mask/table and a geometry pointer to descriptor zero; zero mode fields; frame reservation/companion flags | Selects a legal configuration branch and exercises reservation, not the upstream mode-selection policy or physical input. The addresses of all four outputs still come from the stock pool. |
| Driver table/handles and geometry slice restored from the master's scatter initializer; ordinary properties at their BSS state | Provides stock startup values without claiming full boot or active-camera settings. The guest runs its own memory clear and copy helpers; the bench does not replace them with a pixel producer. |
| Mapped MMIO, no sensor, backing DMA, timer or device IRQ | Makes CPU register programming observable, not device execution. Sentinels distinguish stores from initial memory. |
| Frame admission envelope, fresh one-element native work list, host aligned heap and single-CPU collection | Provides scheduling and storage, not evidence that a sensor submitted this work item. Original code appends, counts, pops and copies the frame fields. |
| Record supplied in R4 at the sender site; separate decoder entry with the resulting arguments | Establishes the two local argument contracts, not the source of the preceding work, a live callback binding, delivery or completion. |

Run from the root with the pinned environment. Omitting `--check` prints
one build's full JSON; `--check` compares the entire result, including
the control. Trace triples are [instruction PC, address, value]; `null`
for device writes and matching completion means **not observed**.

```sh
py=work/.venv/bin/python
trace=docs/experiments/frontend-surface-trace.json
"$py" -B scripts/check_surface_producer.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check "$trace"
"$py" -B scripts/check_surface_producer.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check "$trace"
```

Acceptance on both masters: exact trace match; changing only the saved
enable-store value in a disposable copy returned FAIL on each. The original
pool replay passed and the MIPU/AVC baseline matched 16/16 cases per build.
The [repository checks](../../AGENTS.md) passed, including 45 unit tests with
both the released and fixed PCM converters enabled. The existing
`scripts/check_imu_rate.py work/vendor/dec6/z30` regression passed at
`-O0` and `-O2` for the original and recovery-policy variants.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.frontend-surface-request",
  "label": "Primary-pool surface: stock frontend output request and no-launch control",
  "anchor": "frontend-surface-request",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/check_surface_producer.py", "scripts/check_pool_origin.py", "scripts/analyze_frame_producer.py", "scripts/check_event_contract.py", "scripts/check_frontend_handoff.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Four stock mode-0 pool descriptors; same command decoder with bit 9 set or clear, same frame flags and one item admitted to the software work list.",
  "limits": "RAM-backed frontend MMIO; no device write, slot progress, hardware status, matched completion or exposed image. Sender and decoder argument windows are independent.",
  "nodes": [
    {"id": "object.frontend-slot-store", "label": "First output-2 destination register store", "space": "runtime-code", "addresses": {"C1.62": "0x102092C4", "C1.70": "0x102092C8"}, "anchor": "frontend-output"},
    {"id": "claim.frontend-output-programmed", "label": "The stock output command publishes four pool backing bases and enables output 2 before frame assignment.", "anchor": "frontend-output", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.batch-retains-primary-descriptor", "label": "The original batch seeds its expectation from list length and preserves the frame's primary descriptor in work record+0x310.", "anchor": "frontend-batch", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.batch-requires-frontend-launch", "label": "Obtaining the descriptor and a positive expected-notice count requires the tested frontend launch.", "anchor": "frontend-batch", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "question.frontend-slot-dma", "label": "What ties an actual slot write to group-5 status and a stock consumer, beyond the model render and the isolated readback?", "anchor": "frontend-boundary", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "condition.frontend-register-model", "label": "Frontend registers are RAM-backed; no device consumes the programmed slot or generates timed status in this replay.", "anchor": "frontend-boundary"}
  ],
  "edges": [
    ["claim.frontend-output-programmed", "depends_on", "object.frontend-slot-store"],
    ["claim.frontend-output-programmed", "depends_on", "claim.video-pool-backing-rotation"],
    ["claim.batch-retains-primary-descriptor", "depends_on", "claim.video-pool-reservation"],
    ["question.frontend-slot-dma", "depends_on", "claim.frontend-output-programmed"],
    ["question.frontend-slot-dma", "limited_by", "condition.frontend-register-model"],
    ["question.frontend-slot-dma", "depends_on", "claim.preview-readback-gate"],
    ["question.frontend-slot-dma", "depends_on", "claim.preview-model-destination-write"]
  ]
}
```

</details>

<a id="preview-writer"></a>

## 7 December: model writes, PREVIEW readback and native service entry

**C1.62 PASS; C1.70 PASS.** Base `59b2684`. Reuse the saved, hash-identified
register writes above; do not replay slot assignment. The question is whether
new bytes imply a change of PREVIEW or group-5 status and delivery of
`0x41072803`. The two builds were executed separately. See the [paired
machine trace](frontend-preview-trace.json) for data and runtime PCs.

### What the original Z7 recorder actually observes

The `tylermcm` Z7 C3.80 recorder (not the Z7 II) on
`codex/z7-sd-display-ports`, commit `86349ec7e68d78fa0637d79d93bc6a6e1effac02`,
is an observer of output memory. [z7_rvp_clip](https://github.com/tylermcm/nikon-z7-extensions/blob/86349ec7e68d78fa0637d79d93bc6a6e1effac02/z7-native-modules/plugins/raw_probe.h#L756-L804)
polls the index; when it changes the recorder samples address, cursor and
state. [z7_rvp_geom](https://github.com/tylermcm/nikon-z7-extensions/blob/86349ec7e68d78fa0637d79d93bc6a6e1effac02/z7-native-modules/plugins/raw_probe.h#L465-L485)
requires state 3, format 2, control 2, an in-range index, matching banks
and plausible geometry. [z7_rvp_rec_frame](https://github.com/tylermcm/nikon-z7-extensions/blob/86349ec7e68d78fa0637d79d93bc6a6e1effac02/z7-native-modules/plugins/raw_probe.h#L678-L710)
chooses the preceding bank, writes **from** that bank to a file and
rechecks the index and timing. It does not record the DMA transaction
**into** that bank. The Z6 II checkpoint has format 6 and a zero second
bank: even the Z7 recorder's prerequisites fail here. Use its independent
samples as comparison points, not its preceding-bank rule.

| Address | Z7 recorder uses it as | Original Z6 II output-2 callback, both builds |
| --- | --- | --- |
| `0x20069A70` | PREVIEW state; value 3 required | Not read on this path. Changing just this word from 3 to 0 leaves the result unchanged. No claim about every firmware routine. |
| `0x20069A74` | Bank index polled for changes | Reads the word, keeps only its low byte at local offset 1. No previous-index arithmetic. |
| `0x20069A78` | Address sampled on index change | Copies the full word to local offset 4; does not look it up from the index. |
| `0x20069A7C` | Cursor sampled on index change | Copies the full word to local offset 8. No comparison against end-of-frame or extent. |
| `0x20069870` | Not the recorder's PREVIEW state | Reads its low byte to local offset 0. This is a different register from `0x20069A70`. |
| `0x200682B0` | Not the polled PREVIEW state | Group-5 pending status. The masked bits 26/27 select the stock readback path. |

### Which model writes the selected memory?

In abaeyens/qemu-expeed `main` at
[663416a2, mipu_fe_produce](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_mipu.c#L80-L132),
the **frontend B producer** renders a sensor scene and writes the result
to every eligible OUT2 address. This is a different function from the
MIPU Y/C plane writer. We compiled the pinned producer, its real memory-range
guard, [renderer](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/fe_model.c#L75-L129)
and sensor/DPCM dependencies. The host supplies a spatially varying 2020×1342
CFA scene, gains, companding table, exposure factor and the four guarded
RAM mappings. The bus adapter records the destination and checks actual bytes.

| Same result on C1.62 and C1.70 register snapshots | Observed |
| --- | --- |
| Configured output, first render | Four writes, including `0x50000000`. **1,146,840 bytes per slot**, identical SHA-256 across the four; 1,146,834 bytes differ from the sentinel in each. |
| Repeat, unchanged model key | Zero writes; old pixels preserved. |
| Exposure factor 1.0 → 1.25 in the same scene | Four writes with a different digest; 890,903 bytes changed per slot. This is not a second physical exposure. |
| Original no-launch checkpoint | Zero writes; all slots remain untouched. |
| Fresh key and previous geometry/addresses, only `0x2006952C` cleared | Same four writes and bytes as the first render. The directly invoked writer is not gated by that enable. |

Format 6 selects depth 2 **and** DPCM in this model. It writes 1140 bytes
per row, not the configured pitch of 2272. For slot zero this is
**[0x50000000, 0x50117FD8)**; the tail through `0x5022E040` and the guards
did not change. The larger value above describes register arithmetic, not
a measured physical footprint. The independent [Z7 diagnostic ingress model](https://github.com/tylermcm/nikon-z7-extensions/blob/86349ec7e68d78fa0637d79d93bc6a6e1effac02/z7-qemu/qemu/nikon-z7-lab.c#L1318-L1345)
accepts different dimensions (1380×918), pitch and a different RAM window;
it reads back its test transfer without producing a completion IRQ. It was
reviewed, not substituted for the Z6 II writer.

<a id="preview-status-route"></a>

### Which status and which message?

- **Model device.** Original [SIF reads and the separate unit tick](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_sif.c#L144-L201)
  use the same register array as the writer. Before and after each render,
  PREVIEW state/index/address/cursor and group 5 are all zero. The separate
  tick consumes `PPC_COMMIT` (`0x20068100=0x80`), not the word
  `0x20068008=0x200`: **group 4** (`0x20068290`) goes 0→0x80 and
  asserts SPI 64 (GIC INTID 96). Group 5 stays zero; no INTID 97.
  The tick also produces 96 with the output-enable field cleared. The
  writer itself sets neither IRQ. The probe calls the tick explicitly;
  the observed sequence is not a timing guarantee.
- **Delivery of the actual model line to stock code.** The host reads
  the native registration arguments and calls only the service whose
  INTID was observed. For 96, the original mode-0 mask prefix gives
  group 4 mask `0x180`. The stock service passes **`0x41072802`** and
  a block with `+0x10=0x80`, `+0x14=0` to the same registered callback.
  It sets a software latch bit `0x200` and reaches the event-flag helper
  with `R1=0x04000000`; the probe stops at helper entry. No PREVIEW
  snapshot or dataset identity is conveyed by this branch. With the
  no-launch checkpoint there is no model line and no service is called.
  This handoff is not an architectural GIC/CPU exception.
- **Separate group-5 diagnostic, with no pixel producer.** Start the
  registered INTID 97 service with a controlled status word. The service
  loads the constant **`0x41072803` before reading PREVIEW**, combines
  the status with the saved mask, and passes the event code and masked
  block to the dispatcher. Bit 26 alone and bit 27 alone both reach the
  callback. For the tags `0x15A / 0x102 / 0x50000000 / 0x50000420`,
  the output-2 local is `0x025A / 0x50000000 / 0x50000420`; the stock
  code also samples output 3, then returns without reading its result
  locals or writing outside the stack. With zero status, moving the
  index 1→2 does not enter the callback. With the identical pending bit
  26 but the **no-launch mask 7**, the dispatcher is reached with masked
  status zero and the callback is not entered. The raw write-back of the
  status is observed; it is not proof the actual hardware cleared it.
  In the pinned SIF model group 5 is not among the modeled
  [write-one-to-clear groups](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_sif.c#L199-L202).

| Runtime landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Registered service body for 96 / 97 | `1020A8F6 / 1020A892` | `1020A8FA / 1020A896` |
| Group-5 pending read / selector-9 call / callback entry | `1020A8AA / 1020A4D2 / 10239068` | `1020A8AE / 1020A4D6 / 10239128` |
| Output-2 group byte / index / address / cursor reads | `1020932E / 10209338 / 1020933C / 10209312` | `10209332 / 1020933C / 10209340 / 10209316` |
| Group-4 flag helper entry / first argument | `1035C41C / C1887C0C` | `1035D374 / C188808C` |

These are local event codes, not a queued completion carrying the PREVIEW tuple.
Nothing in the executed `0x41072803` branch sends the separate work-record
message `0x041B0003`. The previous no-argument batch-return threshold is not
a witness for this render either.

**Evidence boundary:** a write to the saved destination is supported in the
pinned model; a group-5 status change and guest IRQ **caused by that write**
are **BLOCKED on both builds**. The first missing observation is an independent
device trace with the end of the selected slot transfer, the group-5 status
transition and delivery of INTID 97 to the guest. No previous-bank formula,
source-frame identity, encoder consumption, MOV or physical timing follows.

### Offline replay

The eleven original model files listed in
[the hash-checking adapter](../../scripts/check_frontend_model_writer.py)
are from the pinned repository's `qemu/` directory, cached locally at
`work/vendor/frontend-model-663416a2/`. For a separate local source
checkout pass `--model-dir /path/to/qemu-expeed/qemu`. No network,
camera or installation is used by the replay. The guest uses the same
two exact masters and load base as above. The
[stock status runner](../../scripts/check_frontend_preview.py) runs on its
own without the optional model; the combined acceptance command is:

```sh
work/.venv/bin/python -B scripts/check_frontend_preview.py --with-model \
  --check docs/experiments/frontend-preview-trace.json
```

<details>
<summary>7 December evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.frontend-preview-readback",
  "label": "Frontend preview readback, modeled slot writes and paired status controls",
  "anchor": "preview-writer",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/check_frontend_preview.py", "scripts/check_frontend_model_writer.py", "scripts/check_surface_producer.py", "scripts/check_frontend_handoff.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Saved per-build register snapshots; original host-compiled model writer/tick, observed group-4 line delivered to stock service; separate group-5 status and index controls.",
  "limits": "Model output to four slots per render, not exposure identity. Host calls device functions and services without full boot or architectural IRQ entry; group-5 test bits are supplied, not caused by writes.",
  "nodes": [
    {"id": "claim.preview-model-destination-write", "label": "The pinned frontend B model writes scene-dependent DPCM bytes to all four stock-configured addresses, including the selected slot; the native no-launch snapshot produces no write.", "anchor": "preview-writer", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.preview-readback-gate", "label": "Either enabled group-5 bit 26/27 reaches the stock output-2 readback. The callback keeps low index, address and cursor only on stack; an index-only change does not dispatch it.", "anchor": "preview-status-route", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.preview-model-group4", "label": "The separate modeled commit tick produces group 4, not group 5; delivery to its registered stock service reaches event 0x41072802 and the flag helper, not the PREVIEW readback branch.", "anchor": "preview-status-route", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.preview-write-implies-irq97", "label": "A new output-2 render in the tested software model generates a group-5 completion for the selected slot.", "anchor": "preview-status-route", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "condition.preview-diagnostic-status", "label": "Group-5 status in the positive guest-only case is supplied independently of the modeled write; the separate tick did not raise INTID 97.", "anchor": "preview-status-route"}
  ],
  "edges": [
    ["claim.preview-model-destination-write", "depends_on", "claim.frontend-output-programmed"],
    ["claim.preview-readback-gate", "limited_by", "condition.preview-diagnostic-status"],
    ["claim.preview-write-implies-irq97", "depends_on", "claim.preview-model-destination-write"]
  ]
}
```

</details>
