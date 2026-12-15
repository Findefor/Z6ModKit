/* Only included in the disposable Arm virt board. Use the real GIC, timer and RAM. */
#include "sysemu/runstate.h"
#include "mipu_model.h"

typedef struct {
    bool streaming[2], stream_halt[2], halt_drain[2], keep_develop;
    unsigned status[2], regs[2][MIPU_MODEL_REGS / 4], lv_w, lv_h, lv_gen;
    unsigned planes_addr[2][4], planes_gen[2][4];
    int level[2];
    qemu_irq irq[2];
    QEMUTimer *stream_timer[2];
    MipuJob *dev_job[2];
    AddressSpace *as;
    uint8_t *lv_y, *lv_c;
} Expeed6MipuState;

static Expeed6MipuState probe;
static MipuJob shape;
static MemoryRegion probe_mmio;
static uint8_t luma[4], chroma[2];
static unsigned tick_number;
#define MIPU_ST_UNITS_STOPPED 0x14a0000

static void probe_mark(const char *event, unsigned value)
{
    fprintf(stderr, "MIPU-PROBE %u %s %x\n", tick_number, event, value);
}

static void mipu_update(Expeed6MipuState *s, int ch);
static void mipu_stream_arm(Expeed6MipuState *s, int ch) { /* guest gates each test tick */ }
static bool mipu_fe_produce(Expeed6MipuState *s) { return tick_number != 2; }
static bool mipu_fe_covers(Expeed6MipuState *s, uint64_t addr) { return true; }
void mipu_job_from_regs(MipuJob *j, const uint32_t *r) { *j = shape; }

static void mipu_host_develop(Expeed6MipuState *s, int ch, const MipuJob *j)
{
    /* A distinguishable fixture source. No sensor or Bayer arithmetic. */
    s->lv_gen++;
    memset(luma, 0x30 + s->lv_gen, sizeof(luma));
    memset(chroma, 0x60 + s->lv_gen, sizeof(chroma));
    probe_mark("source", s->lv_gen);
}

static bool expeed6_dma_guard_ok(uint64_t a, size_t size, const char *why)
{
    return a >= 0x81000000 && a + size <= 0x81004000;
}

static void probe_plane_write(AddressSpace *as, hwaddr addr, MemTxAttrs attrs,
                              const void *buf, hwaddr len)
{
    probe_mark("write-in", addr);
    MemTxResult r = address_space_write(as, addr, attrs, buf, len);
    g_assert(r == MEMTX_OK);
    probe_mark("write-out", addr);
}

/* PINNED_STREAM_FUNCTIONS */

static void probe_timer(void *opaque)
{
    probe_mark("callback-in", probe.status[0]);
    mipu_stream_cb0(&probe);
    probe_mark("callback-out", probe.status[0]);
}

static uint64_t probe_read(void *opaque, hwaddr off, unsigned size)
{
    return probe.status[0];
}

static void probe_write(void *opaque, hwaddr off, uint64_t value, unsigned size)
{
    static const char *const labels[] = {"handler", "status", "y0", "c0", "y1", "c1"};
    if (off == 0) {
        tick_number++;
        timer_mod(probe.stream_timer[0], qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
    } else if (off >= 4 && off <= 24) {
        probe_mark(labels[off / 4 - 1], value);
    } else if (off == 28) {
        probe.status[0] &= ~value;
        mipu_update(&probe, 0);
    } else if (off == 32) {
        qemu_system_shutdown_request(SHUTDOWN_CAUSE_GUEST_SHUTDOWN);
    }
}

static const MemoryRegionOps probe_ops = {
    .read = probe_read, .write = probe_write, .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = {.min_access_size = 4, .max_access_size = 4},
};

static void probe_install(VirtMachineState *vms, MemoryRegion *sysmem)
{
    probe.as = &address_space_memory;
    probe.irq[0] = qdev_get_gpio_in(vms->gic, 67); /* SPI 67 → INTID 99 */
    probe.stream_timer[0] = timer_new_ns(QEMU_CLOCK_VIRTUAL, probe_timer, NULL);
    probe.streaming[0] = true;
    probe.keep_develop = true;
    shape.w = probe.lv_w = 2;
    shape.h = probe.lv_h = 2;
    probe.lv_y = luma;
    probe.lv_c = chroma;
    probe.dev_job[0] = &shape;
    probe.regs[0][MIPU_OUT_Y_ADDR0_REG / 4] = 0x81000000;
    probe.regs[0][MIPU_OUT_C_ADDR0_REG / 4] = 0x81001000;
    probe.regs[0][MIPU_OUT_Y_ADDR1_REG / 4] = 0x81002000;
    probe.regs[0][MIPU_OUT_C_ADDR1_REG / 4] = 0x81003000;
    probe.regs[0][MIPU_OUT_PITCH_REG / 4] = 2;
    memory_region_init_io(&probe_mmio, NULL, &probe_ops, NULL, "probe", 0x1000);
    memory_region_add_subregion(sysmem, 0x0b100000, &probe_mmio);
}
