# CFexpress/XQD and SD: distinguish the two paths before START

16 December 2026 · Nikon Z6 II · C1.70 primary, C1.62 confirmation.
[PR #35 baseline](avc-stop-pending.md#avc-w8-media-admission) ·
[Trace](avc-w8-slot-routes.json) · [Decision](../STATUS.md).

<a id="slot-route-choice"></a>
## Question and prediction

Does the slot-0 PCI failure generalize to SD, or is SD selected by an
independent signal and forwarded to another path? In that case, lowering
only the SD GPIO bit should enqueue slot 1 and not change slot 0's
configuration traffic. With both inputs present, both slots should be
enqueued separately. With neither present, removal for both should
complete without either storage probe.

## Method and reproduction

Base `a317d9c6b5b9c00ec06d021bf4bef89be7909f33`. The two exact
unmodified EG masters have load base `0x10020000`. Hook addresses below
are runtime Thumb addresses, not package offsets.
[Master hashes and model inputs](mipu-avc-frame-identity.md#inputs-and-method).
Use the project Python environment; tested on macOS arm64, Python 3.9.6,
Unicorn 2.1.4, NumPy 2.0.2 and Capstone 5.0.9.

Each case starts a cold [PR #35 guest](avc-stop-pending.md#avc-w8-media-admission).
Slot-0 presence comes from the same backed card-detect input at
`2B000010`, bit 10. Only at the stock probe does the harness set or
clear bit 14 in the **modeled** GPIO input word `04282014`; all other
bits are preserved. Run the stock queue, worker and driver, including
the existing bounded virtual delays, with the original worker
continuations. Resume another driver or worker turn only when runnable.
Observe typed packet fields, MMIO and callbacks; stop at quiescence
or the first unsupported transport load. Do not execute upper START
or reuse this stopped guest as a resumed capture. No device is opened,
no boot image is patched, and no completion or success is synthesized.

```sh
"$py" scripts/check_w8_slot_routes.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_slot_routes.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p test_w8_slot_routes.py
```

[Runner](../../scripts/check_w8_slot_routes.py) and
[public mutation tests](../../tests/test_w8_slot_routes.py).
Use `--trace` to print the measured record. The public tests do not need
firmware or vendor code.

<a id="slot-route-result"></a>
## Result

`static`, `emulated` · **PASS** for route attribution and negative
controls. **BLOCKED** for a disk, mount, ready-to-write status or a MOV
in this replay. The callback below includes the worker's own result, not
an inference from a wake bit. Hex unless a count.

| Modeled presence | Slot-0 / slot-1 queue operations | Slot-0 PCI config reads | Slot callback results before stop | Slot bytes at stop |
| --- | --- | ---: | --- | --- |
| Neither | Remove / remove | 0 | both `043A0041(043A0080)` | 2 / 2 |
| SD only | Remove / attach | 0 | slot 0 removal only | 2 / 0 |
| CF only | Attach / remove | 12 | slot 0 `043A0040(043A0089)`; slot 1 removal | 1 / 2 |
| Both | Attach / attach | 12 | slot 0 failure only, before SD boundary | 1 / 0 |

C1.70 completes the four arms. C1.62 independently confirms SD only,
CF only and neither. The C1.62 combined arm was not run. The same
configuration triplet `2A80003C/04/34` repeats four times in the two
C1.70 CF-present arms; with no PCI function all reads return
`FFFFFFFF`. A slot byte of 1 after the rejected CF attach is not readiness.

<a id="slot-route-transport"></a>
### SD: transport request, not PCI config

At the active-low getter read `10388188 / 10387474` (C1.70 / C1.62)
the returned GPIO word contains pin 14. The originating call returns at
`10484FA9 / 104840D9` (odd Thumb LR). The present arm reads this pin
once at probe and again in the driver; the absent arm shows only
the initial probe. SD-present sends attach `043A0000` for slot 1 and
dispatches driver tuple `(2,1,0)`. The driver reaches
`104859BE / 10484AEE`. At that call the registers carry `(8,1,8,p)`,
with initialized payload byte 0 = 1 and word `p+4` = 1. Padding is not
evidence. The callback history at that call already contains the slot-0
result, with no slot-1 result. The transport root `C1808930` has its first two words zero,
and `r0=0` at `1038A75A / 10389A46` immediately before
`ldr r0,[r0]`. The run ends **before** that instruction. No SD
completion, filesystem or higher START is observed. A missing
transport initializer is a boundary of this guest, not a defect in the
firmware or a physical diagnosis.

<a id="slot-route-model"></a>
### Model choice

The pinned qemu-expeed `663416a2eebf9ea67c6e4fd3bfe5e05606525975`
[card-detect](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_cd.c)
and [GPIO](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_gpio.c)
sources describe the two modeled input bits. Its full
[SDHCI implementation](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_sd.c)
has both a direct master mapping and a slave mapping; this Unicorn
trace does not establish that the master mapping alone satisfies the
original slot-1 transport. In contrast, the full
[PCIe/NVMe implementation](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_pcie.c)
attaches a raw XQD image to the master, and the pinned
[record launcher](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/scripts/emu/run_emulator.sh)
does so without a slave by default. These are source facts, not
local mount or recording observations; this experiment copies no GPL
device implementation into the project.

### Source audit, 16 December 2026

Nikon distinguishes the movie [Destination](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_03_04.html)
from still-photo primary/secondary slot policy. Its [default settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_01.html)
list CFexpress/XQD for movies. This is a menu contract, not an observed
write. No slot-menu change is needed to test that default.

| Source (main, pinned revision) | Present | Missing or excluded here |
| --- | --- | --- |
| [abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed/commit/663416a2eebf9ea67c6e4fd3bfe5e05606525975), GPL-2.0-or-later, Z6 II C1.70 | `expeed6_install_xqd`: master PCIe config, MSI and QEMU NVMe block backend. `expeed6_install_sd0`: SDHCI and block model. `gpio_set_sd_card` and `expeed6_install_cd` model detection. [build](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/scripts/emu/make_sd_image.py) produces MBR/FAT32 despite the script name. | The short guest lacks PCI function, DMA and filesystem execution. Full-machine SD via the slave adds a second image, boot, link and peer scheduling. [Newer head](https://github.com/abaeyens/qemu-expeed/commit/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209) does not change those device roles. Upstream's partial movie result with empty frames is not pixel proof. |
| [xtd1145/z6ii-fw-lab](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/qemu-patches/hw/arm/nikon-z72.c#L3179), Z6 II lab | QEMU 11 board with SDHCI and optional NVMe; compare the slave SD image setup. | Different integration; do not import the opt-in lab transfer-ready shortcut as admission evidence. Neither a listed controller nor a snapshot proves a committed movie. Source comparison only. |
| [WonderLantern/z5-qemu](https://github.com/WonderLantern/z5-qemu/tree/1541c0221853da086b9350af7ab1cf184301f8c5), Z5 C1.50 | Host file substitution is a candidate for isolated file consumers. | Does not exercise Z6 II slot attachment or FAT allocation. No code or behavior transferred. |

**Next:** use that already implemented XQD path with a fresh
synthetic image rather than writing another NVMe or SD transport
implementation. Establish positive/negative filesystem and available
space checks, then cold START with no lower OPEN. The source of
snapshot `+35` is separate evidence, and no movie-destination menu
behavior is inferred from this preflight probe.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-slot-routes",
  "label":"Native storage probe separates active-low SD and CFexpress/XQD before admission",
  "anchor":"slot-route-choice",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_w8_slot_routes.py","scripts/avc_w8_media.py","scripts/check_w8_media.py","scripts/avc_w8_upper.py","scripts/check_w8_upper.py"],
  "conditions":"Partial cold guest; C1.70 four independent detect combinations, C1.62 three decisive arms. Original queue and worker through finite delays, with scoped GPIO backing.",
  "limits":"No PCI device, SD peer, card filesystem, admission, movie destination selection, START or MOV. Full QEMU devices inform route selection only.",
  "nodes":[
    {"id":"condition.avc-w8-slot-route-fixture","label":"Presence inputs are modeled and transport is not initialized. The guest is not resumed beyond the observed SD boundary.","anchor":"slot-route-transport"},
    {"id":"object.avc-w8-slot-sd-send","label":"Stock slot-1 driver call passes 8/1, eight payload bytes and initialized slot fields.","anchor":"slot-route-transport","space":"runtime-code","addresses":{"C1.70":"0x104859BE","C1.62":"0x10484AEE"}},
    {"id":"claim.avc-w8-slot-inputs","label":"Independent CF and SD detect inputs select distinct slot packets and requests.","anchor":"slot-route-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-slot-both","label":"With both inputs present C1.70 runs both requests in order, and the CF failure callback precedes the SD transport boundary.","anchor":"slot-route-result","evidence":["emulated"],"hypothesis":"supported","builds":["C1.70"]},
    {"id":"claim.avc-w8-slot-sd-transport","label":"The SD request follows a route other than PCI config; in the SD-only run it stops before a transport load with a zero base pointer.","anchor":"slot-route-transport","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-slot-image-ready","label":"Does a backed synthetic card reach native mount and record-ready state without substituting a status or a lower OPEN?","anchor":"slot-route-model","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]}
  ],
  "edges":[
    ["exp.avc-w8-slot-routes","depends_on","exp.avc-w8-media-admission"],
    ["claim.avc-w8-slot-inputs","limited_by","condition.avc-w8-slot-route-fixture"],
    ["claim.avc-w8-slot-both","depends_on","claim.avc-w8-slot-inputs"],
    ["claim.avc-w8-slot-both","limited_by","condition.avc-w8-slot-route-fixture"],
    ["claim.avc-w8-slot-sd-transport","depends_on","object.avc-w8-slot-sd-send"],
    ["claim.avc-w8-slot-sd-transport","limited_by","condition.avc-w8-slot-route-fixture"],
    ["question.avc-w8-slot-image-ready","depends_on","question.avc-w8-media-endpoint"],
    ["question.avc-w8-slot-image-ready","depends_on","claim.avc-w8-slot-sd-transport"]
  ]
}
```

</details>
