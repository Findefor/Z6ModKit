# What FRAME_DONE orders in the QEMU stream callback

The stream timer raises the IRQ line before it writes Y/C. In the tested
single-threaded TCG/icount machine the guest takes that IRQ **after** the
callback returns and observes both updated destination slots. A second tick
with the same develop wakes the guest with the same status and **zero** plane
writes. Thus the status can mean a serviced stream tick even without a new
source image. It does not identify a source generation, a particular completed
codec job, or a physical exposure.

## Sources and discriminator

qemu-expeed main at [663416a2, mipu_stream_tick / mipu_stream_planes_out](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_mipu.c#L310-L417)
and [device notes](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/docs/mipu.rst).
The [cb067484 change](https://github.com/abaeyens/qemu-expeed/commit/cb067484903360e74d77e60fa3f179f86ab640eb)
adds names to register offsets and substitutes them in the MMIO decoder.
It leaves the frame arithmetic and callback order intact. QEMU core 9.1.0,
source archive SHA-256 `816b7022a8ba7c2ac30e2e0cf973e826f6bcc8505339603212c5ede8e94d7834`.
The wrapper checks the board, model source and both header hashes before
generating a diagnostic copy. Arne Baeyens licenses the device source under GPL-2.0-or-later.
The source is an external input to the local build. [QEMU 9.1.0](https://download.qemu.org/qemu-9.1.0.tar.xz)

Competing predictions: an immediately dispatched guest IRQ could observe
old destination data, whereas a deferred guest IRQ should follow all writes
in this callback. We compile the pinned stream tick, redevelop selection,
plane loop, IRQ-level update, and callbacks into a disposable Arm virt board
on QEMU 9.1.0. Trace points bracket synchronous address-space writes and
record status at the real GIC line assertion. QEMU's own `-d int` records
architectural IRQ entry. A freestanding ARMv7 guest takes GICv2 SPI 67
(INTID 99), reads the status and the first actual RAM byte of each of four
planes, reports the values, clears the level and acknowledges the GIC.
The test checker compares the entire sequence per tick.

## Observation

| Timer tick | Injected source | Actual output writes | Guest reads slot 0 and slot 1, Y/C |
| --- | --- | --- | --- |
| 1 | Fresh generation 1 | 6 writes, two Y rows and one C row in each slot | 0x31 / 0x61 in both |
| 2 | Same input and job | 0 | 0x31 / 0x61 in both |
| 3 | Fresh generation 2 | 6 writes to the same destinations | 0x32 / 0x62 in both |

In every case the trace has callback entry → status 0x1000 at IRQ rise →
applicable source develop and writes → callback return → CPU IRQ entry →
guest status and RAM reads → line clear. Two destination addresses share
one develop in ticks 1 and 3. Three timer services expose two fixture
generations. Tick count identifies neither a camera job nor an exposure.
The observation uses one guest CPU and the RR icount scheduler. Its deadline
handling runs due virtual timers separately from the next CPU execution
slice. A raised device line is not a synchronous guest exception.
[Deadline handling](https://github.com/qemu/qemu/blob/v9.1.0/accel/tcg/tcg-accel-ops-icount.c#L69-L88)
· [CPU execution loop](https://github.com/qemu/qemu/blob/v9.1.0/accel/tcg/tcg-accel-ops-rr.c#L230-L264)
· [Timer dispatch](https://github.com/qemu/qemu/blob/v9.1.0/util/qemu-timer.c#L501-L566)

**Substitutions.** The guest gates each test tick. The sensor, Bayer developer,
job parser and DMA range guard are fixtures. The 2×2 source bytes are
deliberately recognizable and the tested job shape stays fixed. The timer,
IRQ controller, TCG, ARM handler and RAM transactions execute inside QEMU.
The full Nikon guest and its native AVC consumer were not run. C1.62 and
C1.70 have no new firmware run here. The earlier, separate
[stock upload and model pixel experiment](mipu-tone-bank-pixels.md#mipu-tone-bank-result)
covers both. Simultaneous guest CPUs, MTTCG and silicon timing remain open.

Evidence tags: `static` for the register and scheduler inspection, `emulated`
for the observed guest IRQ and RAM reads, and `unverified` for silicon and
the Nikon video consumer.

## Register and image semantics

START (0x08, bit 0) schedules a job timer. STOP (0x0c) ends an active stream
with the stopped bit. Channel control 3 ends the stream, and writing RUN=0
while streaming requests a halt observed on a later tick. STATUS is W1C.
PRE_START is named but unmodeled. The job runner uses the result and a
distinct input ring with IN_MODE bit 1 in its stream decision. The exact
hardware mode selection is still a hypothesis.

The public model and author notes describe CMAT → per-channel tone → RGB2YCC
→ Y2Y/Y2C gains. Each gain lookup may weight A/B tables. These are separate
from the two MIPU instances and the two sets of RGB tone tables. The hardware
order of luma conditioning for Y2C remains uncertain. The author reports
12-bit intermediate output on the 10-bit HDMI path; verify plane packing,
pitch and downstream conversion before drawing a conclusion about that
format. There is no encoded AVC bit-depth measurement in this test.

## Replay

From the repository root, set `qsrc` to an **expendable pristine** QEMU
9.1.0 source checkout and `model` to the qemu-expeed pin's `qemu` directory.
The prepare command writes generated files only to the named output
directory. Copy them into that disposable QEMU tree. The following build
ran in isolated Linux arm64 with GCC, Ninja, GLib, pixman, libfdt, zlib
and GNU Arm embedded binutils.

```sh
py=work/.venv/bin/python
out=work/analysis/dec6-qemu/prepared
"$py" scripts/check_mipu_callback.py prepare "$qsrc/hw/arm/virt.c" "$model" "$out"
cp "$out/virt.c" "$out/mipu_probe.inc" "$out/mipu_model.h" "$out/mipu_regs.h" "$qsrc/hw/arm/"
(cd "$qsrc" && ./configure --target-list=arm-softmmu --disable-docs --disable-werror --disable-gtk --disable-slirp --disable-tools --disable-user --disable-download && ninja -C build -j4 qemu-system-arm)
arm-none-eabi-as -mcpu=cortex-a15 -o "$out/guest.o" "$out/guest.S"
arm-none-eabi-ld -Ttext=0x40200000 -e 0x40200000 -o "$out/guest.elf" "$out/guest.o"
arm-none-eabi-objcopy -O binary "$out/guest.elf" "$out/guest.bin"
"$qsrc/build/qemu-system-arm" -M virt,gic-version=2 -cpu cortex-a15 -smp 1 -m 1088M \
  -accel tcg,thread=single -icount shift=3,sleep=off -display none -monitor none \
  -serial none -nic none -nodefaults -d int \
  -device loader,file="$out/guest.bin",addr=0x40200000,cpu-num=0 > work/analysis/dec6-qemu-events.log 2>&1
"$py" scripts/check_mipu_callback.py check work/analysis/dec6-qemu-events.log
```
