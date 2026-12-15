/* Host-only adapter for the pinned upstream front-end producer. */
#include <assert.h>
#include <inttypes.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fe_model.h"
#include "fe_regs.h"
#include "mipu_model.h"

enum { REGISTER_WORDS = 0x2000 / 4, SLOT_COUNT = 4, GUARD_BYTES = 32 };
static const uint8_t sentinel = 0xa5;
#define SIF_SIZE 0x10000
#define FE_OFF 0x8000
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))

typedef struct {
    uint32_t base;
    uint8_t *ram;
    uint8_t *previous;
    uint32_t used;
} Slot;

typedef struct {
    uint32_t span;
    uint32_t count;
    Slot slots[SLOT_COUNT];
    uint32_t destinations[SLOT_COUNT];
    uint32_t lengths[SLOT_COUNT];
} AddressSpace;

typedef struct {
    AddressSpace *as;
    const uint32_t *fe_regs;
    uint64_t fe_key;
    uint64_t fe_addr[SLOT_COUNT];
    bool fe_noted;
} Expeed6MipuState;

typedef uint64_t hwaddr;
typedef struct {
    uint32_t reg[SIF_SIZE / 4];
    int irqppc[5];
    uint32_t units_pending;
    uint32_t req_pending[8];
} Expeed6SifState;

static struct { int intid, level; } irqs[8];
static size_t irq_count;

static void qemu_set_irq(int intid, int level)
{
    assert(irq_count < ARRAY_SIZE(irqs));
    irqs[irq_count].intid = intid;
    irqs[irq_count++].level = level;
}

static SensorScene s_scene;
static double exposure = 1.0;

static double sensor_exposure_factor(void) { return exposure; }
static const char *cluster_tag(void) { return ""; }
static void *g_malloc(size_t size)
{
    void *result = malloc(size);
    assert(result);
    return result;
}
#define g_free free

/* The RTOS overlap guard runs exactly as written. The report-once logging
 * and QEMU clock are not needed in this process; positive slots are outside
 * the guarded range. */
typedef int GHashTable;
#define g_hash_table_new(...) (&warning_token)
#define g_hash_table_contains(...) (true)
#define g_hash_table_add(...) ((void)0)
#define warn_report(...) ((void)0)
static int warning_token;

#define MEMTXATTRS_UNSPECIFIED 0
static void address_space_write(AddressSpace *as, uint64_t addr, int attrs,
                                const uint8_t *src, size_t length)
{
    (void)attrs;
    for (size_t i = 0; i < SLOT_COUNT; i++) {
        Slot *slot = &as->slots[i];
        if (addr == slot->base) {
            assert(length <= as->span && as->count < SLOT_COUNT);
            as->destinations[as->count] = slot->base;
            as->lengths[as->count++] = (uint32_t)length;
            memcpy(slot->ram + GUARD_BYTES, src, length);
            return;
        }
    }
    fprintf(stderr, "Model DMA tried to write outside the fixture slots: 0x%" PRIx64 "\n", addr);
    exit(1);
}

#include "frontend_upstream.inc"

static void assert_sentinel(const uint8_t *data, size_t length)
{
    for (size_t i = 0; i < length; i++) {
        assert(data[i] == sentinel);
    }
}

static void emit_word(uint32_t value)
{
    assert(fwrite(&value, sizeof(value), 1, stdout) == 1);
}

static void emit_preview(Expeed6SifState *sif)
{
    const unsigned offsets[] = { FE_OFF + 0x1a70, FE_OFF + 0x1a74, FE_OFF + 0x1a78,
                                 FE_OFF + 0x1a7c, PPC_STATUS(5) };
    for (size_t i = 0; i < ARRAY_SIZE(offsets); i++) {
        emit_word((uint32_t)expeed6_sif_read(sif, offsets[i], 4));
    }
}

static void sample(Expeed6MipuState *model, Expeed6SifState *sif)
{
    AddressSpace *as = model->as;
    as->count = 0;
    for (size_t i = 0; i < SLOT_COUNT; i++) {
        Slot *slot = &as->slots[i];
        memcpy(slot->previous, slot->ram + GUARD_BYTES, slot->used);
    }
    emit_preview(sif);
    const bool rendered = mipu_fe_produce(model);
    emit_preview(sif);
    emit_word(rendered);
    emit_word(as->count);
    for (size_t i = 0; i < SLOT_COUNT; i++) {
        Slot *slot = &as->slots[i];
        uint32_t length = 0;
        for (size_t n = 0; n < as->count; n++) {
            if (as->destinations[n] == slot->base) {
                assert(length == 0);
                length = as->lengths[n];
            }
        }
        if (length) {
            slot->used = length;
            emit_word(slot->base);
            emit_word(length);
            assert(fwrite(slot->ram + GUARD_BYTES, 1, length, stdout) == length);
        } else {
            assert(memcmp(slot->ram + GUARD_BYTES, slot->previous, slot->used) == 0);
        }
        assert_sentinel(slot->ram, GUARD_BYTES);
        assert_sentinel(slot->ram + GUARD_BYTES + slot->used, as->span - slot->used + GUARD_BYTES);
    }
}

static void emit_ppc_tick(Expeed6SifState *sif)
{
    emit_word(sif->units_pending);
    emit_word((uint32_t)expeed6_sif_read(sif, PPC_STATUS(4), 4));
    emit_word((uint32_t)expeed6_sif_read(sif, PPC_STATUS(5), 4));
    expeed6_ppc_units_tick(sif);
    emit_word((uint32_t)expeed6_sif_read(sif, PPC_STATUS(4), 4));
    emit_word((uint32_t)expeed6_sif_read(sif, PPC_STATUS(5), 4));
    emit_word((uint32_t)irq_count);
    for (size_t i = 0; i < irq_count; i++) {
        emit_word((uint32_t)irqs[i].intid);
        emit_word((uint32_t)irqs[i].level);
    }
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    AddressSpace as = {0};
    Expeed6SifState sif = {0};
    uint32_t *regs = sif.reg + FE_OFF / 4;
    assert(fread(&as.span, sizeof(as.span), 1, stdin) == 1);
    assert(as.span && as.span <= 4 * 1024 * 1024);
    for (size_t i = 0; i < SLOT_COUNT; i++) {
        Slot *slot = &as.slots[i];
        assert(fread(&slot->base, sizeof(slot->base), 1, stdin) == 1);
        slot->ram = g_malloc(as.span + 2 * GUARD_BYTES);
        memset(slot->ram, sentinel, as.span + 2 * GUARD_BYTES);
        slot->previous = g_malloc(as.span);
    }
    assert(fread(regs, sizeof(*regs), REGISTER_WORDS, stdin) == REGISTER_WORDS && getchar() == EOF);
    for (size_t i = 0; i < ARRAY_SIZE(sif.irqppc); i++) {
        sif.irqppc[i] = 32 + PPC_SPI0 + (int)i;
    }
    // The pinned SIF write handler ORs PPC_COMMIT writes into units_pending.
    // Restore the value from the saved one-write snapshot, not an IRQ cause.
    sif.units_pending = (uint32_t)expeed6_sif_read(&sif, PPC_COMMIT, 4);

    s_scene.w = FE_GET(regs, IN_W);
    s_scene.h = FE_GET(regs, IN_H);
    assert(s_scene.w == 2020 && s_scene.h == 1342);
    s_scene.px = g_malloc((size_t)s_scene.w * s_scene.h * sizeof(*s_scene.px));
    for (uint32_t y = 0; y < s_scene.h; y++) {
        for (uint32_t x = 0; x < s_scene.w; x++) {
            /* Synthetic CFA with spatial variation and no clipped channels. */
            s_scene.px[(size_t)y * s_scene.w + x] = 1600 + 300 * (x & 1) +
                550 * (y & 1) + 32 * (x / 8 % 59) + 24 * (y / 8 % 71);
        }
    }

    Expeed6MipuState model = { .as = &as, .fe_regs = regs };
    sample(&model, &sif);
    if (!strcmp(argv[1], "sample")) {
        sample(&model, &sif);
        exposure = 1.25;
        sample(&model, &sif);
    } else {
        assert(!strcmp(argv[1], "control"));
    }
    emit_ppc_tick(&sif);
    free(s_scene.px);
    for (size_t i = 0; i < SLOT_COUNT; i++) {
        free(as.slots[i].previous);
        free(as.slots[i].ram);
    }
    return fflush(stdout) == EOF;
}
