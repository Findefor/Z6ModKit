# MIPU → AVC frame identity on Nikon Z6 II

## Question and discriminator

Does AVC receive the same completed generation of image data that MIPU/IIP
produced, or can a repeated notification or recycled address look like a new
frame? Follow a firmware-derived completion and generation through ownership of
both Y/C planes, ready-slot transition, successful enqueue, dequeue, and pixel
samples at AVC. A repeated notification, reused address with new ownership, or
failed enqueue must remain distinguishable from a new completed frame.

The replay in this card checks a prerequisite. Moving a synthetic backing
allocation must move both MIPU plane registers and the IIP input descriptor in
both allocation paths. That tests shared descriptor construction upstream.

## Inputs and method

| Nikon Z6 II firmware | Nikon package SHA-256 | EG master SHA-256 |
| --- | --- | --- |
| C1.62 `Z6_2_0162.bin` | `cb0bef25b66a1cdc8a055897240d292fb4865ca432bac991aa3d777d7a6d0328` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |
| C1.70 `Z6_2_0170.bin` | `5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |

The EG masters `eg1850_mas_0162a` and `eg1850_mas_01700` come from the stock
containers using the documented local extraction setup. The source file for a
master-only replay is the extracted module. The C1.70 package hash is recorded
provenance for that input. [Module records](../../work/analysis/version_comparison.json) · [Extraction provenance](../../work/vendor/sources.json)

The originals execute as ARM Thumb in Unicorn at base `0x10020000`. Trace
landmarks are runtime addresses, and a byte offset within the master is the
runtime address minus that base. Plane and MMIO addresses are modeled runtime
addresses outside the image. [Per-build landmarks](../RESEARCH.md#profile-controls-on-the-shared-surface)

The reference comes from the shared-surface trace and report at
`9d04b16ddb178d5d86254ed8cbb1784e1f668a26`. The replay is pinned by the commit
containing this card. Method checked on macOS arm64, Python 3.9.6, NumPy 2.0.2,
Capstone 5.0.9, and Unicorn 2.1.4.

```sh
.venv/bin/python scripts/replay_mipu_surface.py \
  --source-162 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin \
  --master-170 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

The C1.62 option also accepts the verified stock package if the existing local
extraction helper and key are available. Keep both inputs local. Each case
starts a fresh model with a synthetic frame, an empty or populated pool, one of
two allocation addresses, one configuration (N-Log or HLG) and one MIPU instance.

## Expected and observed

1 December 2026. `PASS` on C1.62 and C1.70, 16 cases each. Both runs matched IIP
node `01`, the per-instance register destinations, and both plane addresses
across the allocation change and both allocation paths. The mock report with
a changed C plane triggered a difference, and an unknown input produced
`BLOCKED` in both builds with exit code 1. [Recorded reference](mipu-surface-baseline.json) · [Tests](../../tests/test_research_checks.py)

## Evidence and limits

`emulated` and `static` evidence supports shared descriptors in these cases.
Heap storage, slot allocation, locking, and frame inputs are supplied by the
model. The planes are unmapped. Register and descriptor evidence covers settings
and routing. Table selection, application to pixels, descriptor transfer,
frame lifetime, and the pixels seen by AVC are separate observations. The
frame-identity hypothesis remains `unverified` and open. Physical card N-Log
transfer and the file's encoded bit depth remain separate open questions.

## Next step

Locate the original C1.70 completion handler and the code that makes its output
slot ready. Verify the C1.62 counterparts, then trace two generations through
the descriptor handoff with repeated-notification, reused-address, and failed
enqueue controls. Log the first transition that still needs a modeled event.
