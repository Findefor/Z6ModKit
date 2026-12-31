# Stage 48 · Which Nikon service handles one lossless plane?

<a id="nef48-service"></a>

**Static PASS on C1.70 and C1.62.** Both stock Z6 II EG masters have
a queued **single-buffer** path for opcode `42192C42`. It programs the
RAW block and returns three counters and two flags to the descriptor
before calling the request's completion function. Two such requests,
**not** the two channels of one descriptor, are the candidate for
[the wide preview planes](nikon-route47-direct.md#route47-ztools).
This card does not assert that a job ran, a frame was current, an NLC
was closed, or the physical camera supports this use. Hardware NO-GO.

## Competing predictions and sources

If the Z7 II constants in words 13 and 14 are needed for this recipe,
the Z6 II adapter must read them even with word 12 zero. If optional,
a zero branch must bypass both loads and supply a deterministic value
to the driver. Compare the nonzero branch, sibling opcodes and actual
device model as controls. Indexes are decimal and zero-based; addresses,
offsets, masks and event codes are hex. Thumb sites are even PCs;
function pointers include the state bit. EG load base `10020000`,
file offset = PC − base, not an address in the outer update package.

* [xioi Z6 II RAW12](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/z62_extensions/plugins/raw12_video.h#L1086-L1196)
  and [capacity selection](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/z62_extensions/plugins/raw12_video.h#L2238-L2249):
  slot-specific descriptor and context. Releases the semaphore after
  posting. Direct-source diagnostics check callback code and size.
  [Hardware-reported](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/docs/research-notes.md#L2916-L2927):
  C1.70 4K RAW12, CFexpress 208/208, two source-change markers;
  a separate SD trial 33/90, median submit-to-callback 30.22 ms vs
  98.25 ms write. Neither markers nor a slot ID establish the bytes
  read. Not our measurement or evidence for two planes.
* [JKWTCN Z7 II N-Log](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/lossless.h#L4-L45)
  ([dimensions](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/capture.c#L29))
  and [sequential submit](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/lossless.h#L210-L268):
  one reused descriptor, context zero, semaphore through wait,
  terminal code, 256-byte guard, word 23, byte and pixel counts
  checked before publication. Transfer the separation of planes and
  checks, **not** addresses, graph number or physical timing.
  Both headers MIT; comparison only, no plugin imported.

<a id="nef48-options"></a>
## Descriptor → RAW registers

`D` = 27 32-bit words. Both recipes zero unspecified fields.
`T` = 48 hex bytes on the worker stack; offsets on the right are
relative to MMIO `20204000`. Width, height and pitches below are decimal.

| D | xioi / Z7 II | Z6 II path for 42192C42 |
|---|---|---|
| 0 | Both 00020001 | First three bytes → T+0…2 → +40 (bit 16 set for lossless; low three bits 2). T+4 = 0 → **+44 mode 0**, not mode 2 copy. |
| 1, 2, 3 | Source width, height, zero / 1920, 1080, zero | +4C, +50 low 15 bits; +48 bits 1:0. |
| 4, 5 | Both 11, 200 | +54 low 28; +58 low 14, predictor 512 decimal. |
| 6, 7 | Local code/length arrays / pointers 119B59AC, 119B5A9C | 15 word-stride entries each → +5C and +98 arrays, 14 and 4 bits. Z7 pointer contents **not** established from its C header. |
| 8 | Output pitch × height or dynamic UHD payload budget / 3 MiB | +D4 low 29, independent of destination pitch. |
| 9…11 | Zero | Optional second tables at +D8, +114, +150; no loads from the tables here. |
| 12, 13, 14 | 0,0,0 / 0,10 decimal,AB | T+30…32 → +184 bit 0, +188 low 4, +18C low 8; **all zero** in either recipe on these Z6 II adapters. |
| 15 | Zero | LUT pointer only on alternate first-byte-zero path; T+0C zero here. |
| 16, 17 | RAW source, input pitch / staged Y then UV, pitch 2880 | T+38,+3C → +400,+404 (pitch low 16). |
| 18, 19 | Output slot, same pitch / packet plane destination, 2880 | T+40,+44 → +420,+424 (pitch low 16). |
| 20, 21 | Both 05040017, zero | Mask OR 06060109 → +20; optional IRQ-level callback for matched bits at D[21], **not** request completion. |
| 22, 23 | Cleared | IRQ status bit 3 and bit 0 latched separately as flags. |
| 24…26 | Cleared | Results +194,+198,+19C; only middle word is encoded bytes. |

**Required-constants hypothesis refuted** (`static`). At
103B788E / 103B6B32 the adapter tests the **whole** D[12] word.
CBZ → 103B78B6 / 103B6B5A clears T+24,+28,+2C,+31,+32. The nonzero
fall-through loads the low bytes of D[13],D[14] at 103B789E,103B78A6 /
103B6B42,103B6B4A. Driver stores to +188,+18C at 103B27F2,103B2800 /
103B1A96,103B1AA4. The model stores them but never feeds them to the
codec. This says nothing about nonzero modes on physical Z7 II.

After locating both versions independently, the adapter's 148 bytes
and the driver's 530 + 38 code bytes (skip the literal pool; second
span at 103B2848 / 103B1AEC) match across builds. Compare literal
values separately; identical PC-relative instructions alone do not
guarantee the same destination.

The two exact 15-word tables from the RAW12 comparison occur once each
in each EG master. Own addresses, codes / lengths:
C1.70 **119C64AC / 119C659C**, C1.62 **119ADB64 / 119ADC54**.
Independent check: lengths by magnitude category
`5 5 4 3 3 2 3 3 4 5 6 7 7 0 0`; in ascending code order
`5 4 6 3 7 2 8 1 9 0 10 11 12`, start at zero and advance
by 2^(14−length); the last two unused words are zero. Existence does
not prove a stock movie selects those tables.

<a id="nef48-chain"></a>
## One request, one result

| Role (in order within each path) | C1.70 | C1.62 |
|---|---|---|
| Queue Q; init registering handler in Q+24 | C1D52D34; 103B7AC4 | C1D502B4; 103B6D68 |
| Synchronous constructor / lock wrapper / its own callback | 103B7C5E / 103B7BD2 / 103B7C24 | 103B6F02 / 103B6E76 / 103B6EC8 |
| Take / release semaphore at C1809650 | 1035D1D6 / 1035D1BA | 1035C27E / 1035C262 |
| Post → queue helper → request self-link | 103B7BC0 → 1038786E → 103D651C | 103B6E64 → 10386B5A → 103D56EC |
| Worker loop → handler → opcode 42 branch | 103D64D4 → 103B79E8 → 103B7A36 | 103D56A4 → 103B6C8C → 103B6CDA |
| Project request → adapter → driver | 103B7974 → 103B784A → 103B260E | 103B6C18 → 103B6AEE → 103B18B2 |
| Mask / start / wait | 103B2868 / 103B25F0 / 103B7734 | 103B1B0C / 103B1894 / 103B69D8 |
| IRQ registration / GIC 121 handler / service callback | 103B248E / 103B2424 / 103B7AE4 | 103B1732 / 103B16C8 / 103B6D88 |
| Copy counters → result helper; final BLX | 103B7D3A → 103B28C0; 103B7AC0 | 103B6FDE → 103B1B64; 103B6D64 |

1. Seven-word request R: three queue words, callback, opcode, D pointer,
   context. Q+20 is the queue handle, **not** available slot count.
   R[2] becomes &R, R[1] becomes 2; the receiver follows +8 and
   invokes Q+24 with R. Keep R, D, tables and payloads valid until
   the matching callback. Semaphore take forwards r1 to the RTOS;
   success returns 1. The stock synchronous constructor supplies its
   own callback, zero context and waits for event 10; do not assume
   that wait is signaled by an arbitrary caller callback.
2. Handler stashes D at C180963C+0C and D[20] at +20. Sibling
   opcodes ending 41 and 44 select different adapters (T+4 = 1 or 2).
   For 42 the driver sets up **one** source and destination, clears
   software counters C1801F00/04/08 and starts via +08 bit 0.
3. IRQ reads and acknowledges +2C; bit 8 copies +194/198/19C into
   those counters. Device callback receives 41052401 and status;
   masks 02020000 and 04040017 signal events 8 and 2, bit 8 signals
   event 1. Wait logic tests event 1 for success. After either
   result, flags and counters are copied out, then non-null R[3]
   is invoked with r0=42192C02 (success) or 42192C12 (failure),
   r1=R[6]. The ID is **software context**, not a hardware tag.
   Neither a completion IRQ nor an old nonzero D[25] proves a write.

<a id="nef48-limits"></a>
## Model boundary and reproduction

[RAW model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_raw.c#L69-L112)
chooses 12 bits for 2880×8/1920 < 14, ignores destination pitch
in mode 0 and arms a fixed 1000 µs virtual timer even after an
encoder error. Only a nonnegative return updates +198. No modeled
pixel count at +19C: do not infer physical Z7 semantics from a zero.
[Encoder](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/nef_model.c#L62-L110)
requests a full input pitch per row and writes min(full bytes, cap)
for a positive cap; an unchanged guard cannot detect truncation.
Next check actual reads, write span, generation, error controls and
full decode independently for each matching request, not just status.

[Counter](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_counter.c#L14-L34):
04266008 low 32 bits of virtual time at 48 MHz, 0426600C high.
Use unsigned deltas under one wrap. Thumb delay 103DEC94 / 103DDDBC
leads to ARM 101045A4 / 10104570, SVC 6, IP=80520100
([C1.70 identification](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/programs/z6ii/z6ii.h#L48-L51)).
Requesting a millisecond does not measure scheduler latency or card speed.

Base c4e61fc, unmodified [master identities](../../work/analysis/version_comparison.json)
from the respective stock packages, SHA-256 below. Capstone distribution
5.0.9. Under [host admission](../research-storage.md), with M170/M162
the respective local EG master paths:

```sh
python3 scripts/check_nikon_nef48_service.py C1.70 "$M170"
python3 scripts/check_nikon_nef48_service.py C1.62 "$M162"
```

[Checker](../../scripts/check_nikon_nef48_service.py): exact master,
selected Thumb sequences, literal pools, distinct adapters and complete
table comparison, supplemented by manual control-flow review. Both
PASS. Swapped build labels refused. Against `tables` alone, copy the
first 12C hex bytes at the codes address into memory (base = BASE);
toggle bit zero of each of the 15 words at 0 and F0 separately:
30/30 rejected per build. No modified master, execution or new trace.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nef48-service",
  "label":"Stock NEF request, RAW device program and callback",
  "anchor":"nef48-service",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nef48_service.py"],
  "conditions":"Read-only EG master disassembly and independent table checks; pinned RAW device source review.",
  "limits":"No guest run, plane ownership, decode, service throughput or hardware claim.",
  "nodes":[
    {"id":"claim.nikon-nef48-service","label":"Opcode 42192C42 projects one source and destination into RAW mode 0 and returns flags, three counters and request context.","anchor":"nef48-chain","evidence":["static"],"hypothesis":"supported"},
    {"id":"claim.nikon-nef48-option","label":"Descriptor words 13 and 14 must be set to Z7 II constants for the D[12]=0 recipe on Z6 II.","anchor":"nef48-options","evidence":["static"],"hypothesis":"refuted"},
    {"id":"object.nikon-nef48-handler","label":"NEF queue handler","anchor":"nef48-chain","space":"runtime-code","addresses":{"C1.70":"0x103B79E8","C1.62":"0x103B6C8C"}},
    {"id":"object.nikon-nef48-irq","label":"RAW GIC 121 handler","anchor":"nef48-chain","space":"runtime-code","addresses":{"C1.70":"0x103B2424","C1.62":"0x103B16C8"}}
  ],
  "edges":[
    ["exp.nikon-nef48-service","depends_on","question.nikon-route47-nef"],
    ["claim.nikon-nef48-service","depends_on","object.nikon-nef48-handler"],
    ["claim.nikon-nef48-service","depends_on","object.nikon-nef48-irq"],
    ["claim.nikon-nef48-option","depends_on","object.nikon-nef48-handler"]
  ]
}
```

</details>
