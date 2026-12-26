# Internal N-Log: where does compatibility actually get decided?

**Stage 33 · 26 December 2026 · Z6 II · C1.70 discovery, C1.62 verification.
Offline, original EG code.** There is an upper software decision **and**
a separate connection policy. Starting with log active is rejected;
connecting after START does not switch the recording producer. A third
mechanism defers application of the output change **during teardown**.
It does not explain the earlier refusal to connect. No physical
encoder ceiling or internal log recording has been demonstrated.

## Two inputs to the same decision

```text
saved output request ───────────────────────────┐
EDID → 4206101E → display +2D4 → +2D0 callback  │
    │                              │           │
    │                       controller 2C      │
    │                 row busy ─┘     └ ready  │
    │                 slot 5 / 45       │      │
    │                 retry ↺       3300=1 ────────┐
    │                                   │      │   │
    └── sampled display ──┐    bit 2000 / event 6  │
                          ↓             ↓      │   │
START / STOP → latch 3/5 → output builder ←────┘   │
                          │ +44 comparison         │
                 40000113 if changed               │
                 40010000 common                   │
                          ↓                        │
               resolver → pending descriptors      │
                          ↓                        │
       dirty callback → queue → scheduler gate     │
                    mask≠0: retain work            │
       owner clears 80h → direct re-entry          │
                          ↓                        │
              rule → live 16A5 / 1688 / 16BF ──────┤
                    │                              ↓
                    │                 REC snapshot + reason cache
                    ↓                       ↓              ↓
           chooser → MIPU RGB       key test → intent → upper recheck
                    ↓                                      ↓
           W8 → IIP → W1 ─── potential input ───→ START / lower AVC
                                                       ↓
                                    packets → MOV writer → virtual FAT
```

Arrows denote **dependencies, not a single successful execution**.
In particular N-Log identity at W1, a successful admission, and an
AVC read do not all come from one stock boot. The START notification
is part of preparation; the success site is later. STOP is not close.

| Transition and evidence | C1.70 / C1.62 | Limit |
|---|---|---|
| Report → display → connection: **CONFIRMED**, stock code in [slices](../experiments/nikon-output-request.md#request-connection) and [boots](../experiments/nikon-lifecycle.md#lifecycle-requests) | Same 2→1 change, command and row policy. D: 32+16 / 31+17 denied attempts in states 6+7. | Not a physical EDID or real retry frequency. |
| Owner event → build: **CONFIRMED**, [separate causes](../experiments/nikon-output-request.md#request-movie) | Same 3C/3F latches; START and STOP saved LR differ on each build. C1.62 Q can consume latch 3 before the first phase transition. | The retry is not the STOP request. No universal ordering of latch take and phase change. |
| Candidate → effective properties: **CONFIRMED**, [queue and publication](../experiments/nikon-lifecycle.md#lifecycle-gate) | Q callback in ring slot 43 / 37. Both pass the same 19 ordered entries into 216 after the mask clears. | Not a file-close callback or a general ban on changing color while recording. |
| Live properties → RGB: **CONFIRMED** for register contents. [Ordinary load controls](../experiments/nikon-lifecycle.md) and [same-RAW comparison](../experiments/nikon-live-color.md) | D: first full log set at 41.856 / 41.799 s, after all observed recording jobs. E: log registers in 485 / 484 jobs. | Pixel effects are measured in the model separately. Table hashes do not identify a frame. |
| Snapshot → REC: **CONFIRMED**, [two checks](../experiments/nikon-recheck.md) | Both: 3300 qualifies the FHD log reason 200h. Q has a brief 0/0/1/0 snapshot and 1:0 cache before 1/0/1/0 and 0:512. | An allowed cache is neither a fresh recheck nor an accepted START. This interval precedes the measured RGB upload. |
| START → live processing: **SUPPORTED** continuity, [W versus X](../experiments/nikon-start-inheritance.md#nikon-start-live) | Both: metadata copy, lower preset 1/2/0 in W; 80 refreshes and 80 initializers in the active interval and matching preview. No new wide layout commit until after STOP. | Existing Off processing, not a log START. A mandatory N-Log reset is **UNKNOWN**. No hit on the specific cold job-9 builder. |
| W8 → IIP → W1 → AVC: **SUPPORTED** intersection, [original commands](../experiments/nikon-route-scope.md), [conditional pixels](native-nlog-pixel-delivery.md) | Both: common FHD addresses, one distinct decoded log picture in the **separate** lower model session. | Supplied phase, OPEN and task turns; actual camera reads, precision, freshness and continued ownership **UNKNOWN**. |
| Packets → storage: **CONFIRMED** guest path for compatible streams, [writer](../experiments/nikon-writer-scope.md) | Admitted arms on both builds reach join and close; existing model supplies AVC. | No new log MOV. Closing does not verify time, color metadata, media bandwidth or native encoding. |

## Mode assessment · 30000/1001

[Published controls](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html),
[original restrictions](../experiments/nikon-recheck.md),
[34 encoder presets](../experiments/nikon-encoder-capability.md) and
[writer boundaries](internal-nlog-feasibility.md) are distinct evidence.
Output depth in the setup menu is **not** coded depth on the card.

| Layer | FHD 8-bit derivative | FHD 10-bit | UHD 8-bit derivative | UHD 10-bit |
|---|---|---|---|---|
| UI | No internal log choice | External 10 only | No internal log choice | External 10 only |
| Admission with requested HDMI 10 log | 200h before intent | Same; no independent 10-bit card switch | 800h precedes tone even for a proposed narrow derivative | Same wide-output veto |
| Lifecycle | Early denied; late applies after STOP | Same measured FHD output policy, no coded-depth test | UHD cold lifecycle untested | UHD cold lifecycle untested |
| Color | Stock log tables; levels and quantization need measurement | Tables do not establish numeric precision | FHD measurements not UHD proof | Precision and clipping unknown |
| Routing | Conditional same objects; not continuous | Wide W8, no established wide W1-to-codec path | No equivalent UHD chain established | Packing, geometry and scheduling open |
| Physical AVC | Ordinary FHD program consistent with 8-bit 4:2:0 | No demonstrated high-depth program | Ordinary UHD presets, not log proof | No demonstrated high-depth program |
| MOV | Compatible diagnostic FHD closes | Software-only wide sample control, not hardware | FHD SPS in modeled UHD is a failed control | No matching native parameter sets verified |
| Physical unknowns | Inlet format, simultaneous readers, lifetime | Also low bits through IIP and codec | Also scaling, memory and rate margins | All preceding plus sustained precision |
| Stock / engineering | **BLOCKED / PLAUSIBLE**, priority | **BLOCKED / UNKNOWN** | **BLOCKED / PLAUSIBLE**, weaker | **BLOCKED / UNKNOWN** |

No new 10-bit codec experiment: the stock configuration evidence has
not established a wider card inlet. No reason to wait for one before
investigating FHD 8-bit. An 8-bit log derivative is not the specified
10-bit HDMI output. The [external comparison](native-comparison.md)
suggests tracking each consumer separately, not importing another
camera's addresses or capabilities.

## Highest-value next discrimination

**Does a stock output transition ever leave the log producer settled
while the independent recording qualification is absent?** The
Q snapshot alone is a false positive: the next connection qualifies
the veto before the complete log RGB load. Start from the approved
wide Off and rejected early-log controls. Compare the reverse direction
on a ready virtual card: observe which of withdrawal of 3300, fallback
selection, RGB replacement and upper recheck wins **after** a verified
log upload. Track source and epoch through the actual refresh callback,
not a saved menu byte. First inspect the existing disconnect captures;
add only missing observer sites. A key, if handled, must pass both
checks and keep the same active tables on **fresh** jobs through
admission. If every legal path invalidates color first, identify that
first invalidating writer rather than advancing to a long movie.
A positive result would still need coherent W1 consumption, native
encoder characterization and independent pixel verification. No
hardware action is authorized by this experiment.
