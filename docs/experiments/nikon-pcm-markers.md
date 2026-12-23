<a id="nikon-pcm-markers"></a>
# Does exact PCM duration imply RAW-synchronous recorded sound?

**No.** In the [60-picture handoff control](nikon-handoff.md) the
coded duration is exactly 96,096 stereo frames at 48 kHz. Previously
silence made a duration match indistinguishable from a complete, timed
source. Predict consecutive RX indices, no old or zero tail, and pulses
within one stereo frame of the matching RAW picture PTS if aligned.
Do not reset time at the first coincident picture.

## Clock and source

Static: pinned qemu-expeed `663416a2eebf9ea67c6e4fd3bfe5e05606525975`,
[`qemu/expeed6_audio.c`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_audio.c), SHA-256
`a3eee26cded14d25fe72ae3ff36b92f878241cf52e5871dc9532fd5ab9815e5c`.
`audio_dma_kick` allocates zeroed RX data and schedules the block
from max(virtual now, RX busy-until) for bytes / (48000 × 4) seconds.
An arm is not a completion. Another kick or cancellation can retire a
pending transfer. The 24 kHz TX WAV path is **not** the microphone.

Emulated: keep this scheduler, original destination, write and
`hdmac_finish`. Only with LAB_PCM present, allocate an index range at
each RX arm (including those never completed). Before the completion
write, synthesize stereo LE16: L = low 14 index bits, R = next 14
bits, plus bit 14 in R for the sample containing a RAW event.
The marker is generated from the same virtual clock as TP raw, at
floor((RAW ns − block start ns) × 48000 / 10⁹) within that block.
Only events already observed at completion participate. This is a
digital timing fixture, not microphone acoustics or a model of exposure.
No address, guest decision, writer payload or MOV is fixed up afterward.

Recompute each completed block's hash from the arm, times and RAW events;
require successful bus status. Decode the first index, verify the partial
head and each complete block to the next arm without completion. Compare
the residual nonzero bytes to the last completed RX at that destination,
then check all trailing zeros. This tests where bytes **match**, not the
exact guest instruction that copied or cleared them. The file is the
original FAT readback. Check every PCM packet's location, bytes, PTS and
DTS against the sample tables with and without edits; repeat full handoff
verification for the matched silent control and compare RAW, video input,
VCL and source/sync times for all 60 pictures.

## Measurement

C1.70 exploratory, C1.62 decisive verification, STOP key 41.960 s:
**guest, host and measurement PASS** on each. **Continuity and alignment
FAIL** on each. The corresponding silent MOVs contain zero PCM only;
all 60 pictures and their source/sync times agree with the marked runs.

| Build | Fresh start ns | Fresh end ns (exclusive) | Fresh / older / zero stereo frames | RX reuse address |
|---|---:|---:|---:|---|
| C1.70 | 40632095296 | 42339095296 | 81936 / 2064 / 12096 | 0xc842e7c0 |
| C1.62 | 40632052736 | 42339052736 | 81936 / 2016 / 12144 | 0xc842e740 |

Both first samples decode to index 903048: 14,160 into the block at
888888, then three complete 24,024-frame blocks. The last fresh index
is 984983. The **next** arm (984984) lacks completion. The next bytes
instead match the beginning of index 720720, the most recent prior
completion at that same guest bus address, 11 DMA periods earlier.
This is a 5.505 s jump back from the expected next source time.
Addresses above are modeled runtime destinations, not master offsets.
No specific cancellation cause or guest last-read time is established.

| Build | Recorded pulse FE / video FE | Common | Pulse minus coded picture (samples) | Pulse minus edited picture (samples) |
|---|---|---:|---:|---:|
| C1.70 | 158–208 / 146–205 | 48 | −17695.2…−17691.2 | −16093.6…−16089.6 |
| C1.62 | 163–213 / 151–210 | 48 | −17741.4…−17738.0 | −16139.8…−16136.4 |

Of 51 pulses, three have no coded picture; the first twelve pictures
have no corresponding pulse in the file. The matched pulses are in
the exact containing sample bins on the common virtual timeline,
but **zero** are within one sample of the same picture's MOV PTS.
Audio leads by about 369 ms coded or 335–336 ms edited. Subtract
i × 1001 × 48000 / 30000 from the pulse's zero-based MOV index for
coded picture i (zero-based). The video edit starts at 1001 ticks;
59 pictures are shown and audio has no edit, so the difference increases
by exactly 1601.6 samples. Only 20 video PTS have explicit CTTS entries;
the rest follow ffprobe's zero-extension interpretation, not a claim
that missing entries store zero. Pictures 13–20 alone provide eight
common, explicitly timed counterexamples per build without relying on
that interpretation.

For regression pin the measured first index, reuse boundary and per-schedule
cut lengths after deriving them from the captures. The checker rejects
a one-stereo-frame shift, a duplicate DMA block and a swap of adjacent
blocks on the real complete-block span, all length preserving. These
are in-memory negative replays, not changes to the MOV or guest.

### Neighboring STOP control

Move only the STOP key from 41.960 to 41.950 s. Predict either no
change at fixed coded length or 480 fewer stereo frames before silence
if the cut tracks the requested key time directly. **Both refuted.**
Independent cold guests on C1.70 and then C1.62: PASS. The guest
finished witness moves earlier by 15,997,968 / 14,351,672 ns, not
exactly 10 ms. At 41.950 s:

| Build | Fresh / older / zero | Change in older count | PCM frame indices changed (zero-based) |
|---|---:|---:|---|
| C1.70 | 81936 / 2016 / 12144 | −48 | [83952, 84000) |
| C1.62 | 81936 / 2064 / 12096 | +48 | [83952, 84000) |

Compare the two stsc-ordered PCM payloads per build by four-byte frame.
The pulse maps, first index, fresh break, absent completion, older
source, all 60 RAW and VCL hashes and RAW/sync timestamps stay unchanged.
Not every internal address agrees: on C1.70, picture 60's original W8
changes from 0xc2d2e6e1 to 0xef5a6a00 and the resolved W8 from
0xedb82c00 to 0xef5a6a00. No such change on C1.62. These controls
identify a one-millisecond difference with **opposite signs**, not a
general rounding rule or a proof that W8 caused the tail.

## Private reproduction

Use the [active mounts and pins](nikon-active.md#reproduce-privately)
from base ec38204, read-only verified ARM masters (load base 0x10020000,
no new firmware offsets), isolated Linux with networking disabled.
Preserve the #101 bound control, FE55 hold, W8 selection and W1
redirection. There is no encoder read override. This does **not**
establish native N-Log admission or unmodified buffer ownership.
Use fresh outputs, a combined sibling .log, and a same-build silent
60-picture handoff capture as control. Relink in the pinned build:
ELF `426dd35a96fe36a6c8ea6e09426e3fa406ea6554bb440c4e87670cd69b0d870a`.

```sh
python3 /tools/relink_nikon_pcm_markers.py
LAB_QMP_BARRIER=1 LAB_ACTIVE=handoff LAB_PCM=1 python3 /tools/run_nikon_live.py \
  capture "$build" /master /vendor /out/replay --arm late --observer rec \
  --tone nlog --schedule preroll_early --end-at 48
# On the host, using its same-build verified command tape only for replay:
python3 scripts/check_nikon_pcm_markers.py "$capture" --control "$silent" \
  --model "$model" --iip "$iip" --tape "$same_build_verified_live300/live-route.bin"
```

For the neighboring STOP replace run_nikon_live.py with
run_nikon_pcm_neighbor.py and add --neighbor to the checker. The
60-picture schedule family label stays the same; run.json and key
edges must independently agree with the requested STOP.

Hardware NO-GO. Next: trace the guest's choice of the initial RX offset
and the final copying and zero-fill decisions against RX ownership;
a file-duration check alone cannot substitute for either.

<details>
<summary>Evidence graph · RX markers in the original MOV</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-pcm-markers",
  "label":"Synthetic RX timing, old buffer suffix and RAW impulse presentation",
  "anchor":"nikon-pcm-markers",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/relink_nikon_pcm_markers.py","scripts/check_nikon_pcm_markers.py","scripts/run_nikon_pcm_neighbor.py","scripts/check_nikon_handoff.py","scripts/check_nikon_active.py","scripts/check_nikon_native_avc.py","scripts/run_nikon_live.py"],
  "conditions":"Active 8-bit 60-picture handoff, original guest writer, timed synthetic RX and silent controls.",
  "limits":"Modeled RX and FE, diagnostic W8/W1 changes. Partial video CTTS uses ffprobe interpretation. No physical timing or proof of the guest copy instruction.",
  "nodes":[
    {"id":"claim.nikon-pcm-markers-tail","label":"The 60-picture file contains a consecutive RX prefix, then bytes of an older completion at the next destination, then zeros.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-pcm-markers-sync","label":"Exact coded duration implies continuous RAW-aligned sound within one sample, before or after edits.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-pcm-markers-stop","label":"Advancing STOP by 10 ms at fixed coded length advances the observed PCM zero-fill boundary by 480 frames.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-pcm-markers-cut","label":"Which producer and writer operations choose the leading skip and stale-to-silent transition?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-pcm-markers-tail","depends_on","claim.nikon-handoff-programmed"],
    ["claim.nikon-pcm-markers-sync","depends_on","claim.nikon-pcm-markers-tail"],
    ["claim.nikon-pcm-markers-stop","depends_on","claim.nikon-pcm-markers-tail"],
    ["question.nikon-pcm-markers-cut","depends_on","claim.nikon-pcm-markers-stop"]
  ]
}
```
</details>
