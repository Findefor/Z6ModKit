<a id="nikon-writer-service"></a>
# What keeps the last triple out of ordinary file service?

The [writer close audit](nikon-writer-closure.md) proved that the
fifth **video** packet arrived, but not why it was never peeked.
This is the separate **pre-roll STOP 42 s** guest, not the 60-picture
active handoff. No new firmware image or modified guest decision.

**Prediction.** If the ordinary worker requires a second, audio-side
queue entry, video occupancy alone cannot establish readiness. The
worker should repeatedly see a nonempty video queue and zero audio
count before it ever attempts the next video peek. Only the observed
counter threshold should arm the specific close fallback. If immediate
SD completions instead explain the missing service, added card latency
may change pending work and the disposition. Test both separately.

## Native path (static and emulated)

Original ARM Thumb masters, base 0x10020000; subtract the base for
file offsets. These are runtime addresses. Lane 0 below is a **queue
lane**, not a list of free ring slots or an encoder bank.

| Observation | C1.70 | C1.62 |
|---|---|---|
| Video / second queue | 0xc1f59880 / 0xc1f598a4 | 0xc1f56e00 / 0xc1f56e24 |
| Count helper | 0x10553a52 | 0x1054fe8e |
| Counts in R7 / R2 | 0x104a7fa4 | 0x104a70d4 |
| No second entry: wait / threshold call | 0x104a7ffe / 0x104a8010 | 0x104a712e / 0x104a7140 |
| Ready R5 / ordinary selector call | 0x104a8020 / 0x104a8056 | 0x104a7150 / 0x104a7186 |
| Second queue peek return / PCM submit | 0x104a797e / 0x104a7a3c | 0x104a6aae / 0x104a6b6c |
| Close flag comparison / additional guards | 0x104a779e / 0x104a77b4 | 0x104a68ce / 0x104a68e4 |
| Flush from close / file close call | 0x104a77c6 / 0x104a77d6 | 0x104a68f6 / 0x104a6906 |

The helper reads a lane count at [queue+0xc] + lane × 32 + 8
under the original lock. Compare the returned video count at each
decision to actual insertions minus ordinary selections. The second
count comes from the adjacent queue; the same base is peeked in the
[PCM submit path](nikon-pcm-origin.md), not the video pop helper.
In this mode, ordinary selection requires both counts positive,
both busy words clear and no veto by the close state. A video packet
with no audio entry increments the word at 0xc18117a8 + 0x24.
At 60 it sets +0x28 and calls the notification routine with mask
0x800. This **does not** change the ready result to true.

Run just the original decision intervals again in Unicorn, mapping the
verified Thumb code read-only and supplying the observed mode and
synthetic counts/flags at entry. Stop before OS calls. With 1, 2 or 3
video entries and 0 audio, the gate stays false. Wait 58 becomes 59;
59 reaches the signal with 60 and flag 1. Changing only audio count
to 1 admits ordinary selection and clears the counter. Zero video,
either busy bit or veto mode 3 prevents it. In the separate close
predicate, one pending video, no submitted video and empty audio
lanes advance to the flush call only with the flag set. Clearing the
flag, removing the video or adding any of the other three counts
branches away. These are local control-flow checks, not a fifth PCM
descriptor supplied to the guest or a successful 63-picture MOV.

## Cold controls

**C1.70 primary and C1.62 verification: measurement and host PASS;
publication FAIL, 60 of 63 in each arm.** The 0 / +8 ms pairs retain
the same selected pre-roll FE and W1 times, all 63 VCL hashes, all
writer-group events through final removal and byte-identical MOV
per build. These are new cold guests with additional read-only stops,
not the old combined logs.

Each run has 116 gate decisions. Counts below are the number of
decisions with those lane-0 occupancies, not capacities:

| Pending video / PCM | 0 / 0 | 1 / 0 | 2 / 0 | 2 / 1 |
|---|---:|---:|---:|---:|
| Decisions | 19 | 85 | 8 | 4 |
| Ordinary selections | 0 | 0 | 0 | 4 |

The first four video groups wait 13, 9, 9 and 2 times respectively
before paired service. Each goes through ordinary peek, video request,
audio peek, submission of 24,024 stereo frames and successful return,
then video release. The last three pictures form the fifth group
(sequence 9); the other queue has no fifth entry at any corresponding
decision. After sequence 7 is released, **60 consecutive waits with
1 video, 0 audio** reach the guard. On 59 of these, close-state checks
reach the flag comparison. The last sees 1, with one video pending,
no video awaiting release and neither audio lane occupied. The
additional guards pass, then the **0x104a77c6 / 0x104a68f6** caller
invokes the flush. The native lane 0 pop removes exactly sequence 9,
followed by the file close call. No video formatter or video FS
request for sequence 9 intervenes. This separates failure of paired
readiness from a full ring or a failed file request.

| Build | Wait 1 ns | Signal ns | Sequence 9 pop ns | First held MSI arm ns |
|---|---:|---:|---:|---:|
| C1.70 | 42562404176 | 45395391384 | 45395611400 | 45398591000 |
| C1.62 | 42560960128 | 45394492264 | 45394689552 | 45397795000 |

### What changed under storage latency?

| Build | Original close ns | Delayed close ns | Change ms |
|---|---:|---:|---:|
| C1.70 | 45406809752 | 45557876008 | +151.066256 |
| C1.62 | 45406985704 | 45557253600 | +150.267896 |

All 29 measured held MSI deliveries per guest match the selected delay.
Crucially, the first arm is **after removal** of the fifth packet.
This tests downstream finalization, **not** pre-selection filesystem
contention. The close markers above are the original post-join close
observations, not the last storage interrupt. Only the delayed arms
have an extra dispatch through 0x104a8032 / 0x104a7162, after native
fs_close entry. It makes three **empty** pop attempts on lanes 2/0/1.
That caller, identified statically in the earlier close audit, is not
the one that removes this packet.

## Reproduction and limits

Use the [writer closure mounts](nikon-writer-closure.md#reproduce-privately)
and full observer environment from ec38204, immutable masters and fresh
private outputs with combined sibling .log files. Linux ARM64/QEMU 9.1.0,
network disabled. The relinker uses the same diagnostic pre-roll and
drain probes. This is a separate guest from the active PCM experiment.
No camera, hardware test or firmware change. Hardware NO-GO.

An exploratory SDHCI delay produced **no** observed write completions on
that controller; it cannot measure card load. The runner mounts its FAT
image as Z6II_XQD, a PCIe NVMe device, despite the image builder's name.
Use the actual [pinned PCIe implementation](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_pcie.c),
SHA-256 `f459387eab06a72bf4bc4c47e886526fb5702272196f37fe3f7e94b669643443`.
After virtual 40 s, while the model settles block work, vary only
the existing held MSI timer from 20 to 8020 µs. Log the held bits,
actual schedule and delivery; no delayed payload copies. This is
interrupt latency for the modeled storage path, not a physical
throughput benchmark. Other interrupts and guest code are untouched.
ELF: `0290b27dc9ae01bef34b90304bc20c52088b6eb33f3de3410d689ddf040381d0`.

```sh
python3 /tools/relink_nikon_writer_service.py
# Per build, once with ms=0, once with ms=8, fresh outputs each time.
LAB_QMP_BARRIER=1 LAB_XQD_MS="$ms" python3 /tools/run_nikon_writer_service.py \
  capture "$build" /master /vendor /out/replay --arm late --tone nlog \
  --observer rec --schedule preroll --end-at 48
# On host, using the same-build independent compressed reference:
python3 scripts/check_nikon_writer_service.py "$fast" "$slow" "$reference_movie"
```

The pair checker reports measurement separately from publication.
It verifies the source, compressed bytes, DMA, staging, all resident
slots, ordinary requests and the exact slot-4 flush through FAT, plus
the new gate trace. The independent compressed reference provides bytes,
not a timeline for either tested guest. The experiment leaves open
why no fifth audio packet becomes available in this fixture and how
to model it without feeding data to the guest artificially.

<details>
<summary>Evidence graph · ordinary writer and paired queue timeout</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-writer-service",
  "label":"Native paired writer gate, wait threshold and storage interrupt latency",
  "anchor":"nikon-writer-service",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_writer_service.py","scripts/run_nikon_writer_service.py","scripts/relink_nikon_writer_service.py","scripts/check_nikon_writer_closure.py","scripts/check_nikon_drain_stage.py","scripts/run_nikon_writer_closure.py","scripts/check_nikon_preroll_tail.py","scripts/relink_nikon_drain.py"],
  "conditions":"Late pre-roll STOP 42 s, paired writer and XQD MSI latency controls, original gate branch replay.",
  "limits":"Synthetic offline pre-roll; no hardware inference. Four ordinary groups published and 61-63 not published. No fifth audio packet injected.",
  "nodes":[
    {"id":"claim.nikon-writer-service-gate","label":"With the last video packet pending and no audio entry, ordinary selection fails before peek. A threshold of 60 sets the observed close guard.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-writer-service-latency","label":"In the 8020 us held XQD MSI runs all 63 pictures reach the movie.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-writer-service-audio","label":"Why is there no fifth audio-side descriptor at ordinary writer readiness?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-writer-service-gate","depends_on","claim.nikon-writer-tail-close-flush"],
    ["claim.nikon-writer-service-gate","supports","question.nikon-writer-tail-ready"],
    ["claim.nikon-writer-service-latency","depends_on","claim.nikon-writer-service-gate"],
    ["question.nikon-writer-service-audio","depends_on","claim.nikon-writer-service-gate"]
  ]
}
```
</details>
