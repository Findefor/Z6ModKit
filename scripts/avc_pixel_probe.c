/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Host shim for qemu/expeed6_h264.c, copyright (c) 2026 Arne Baeyens.
 * The Python loader generates h264-core.inc from the SHA-checked upstream
 * source at 663416a2eebf9ea67c6e4fd3bfe5e05606525975 (GPL-2.0-or-later).
 * No QEMU device registration, frontend clock, or hardware is used here.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define SCALE_MS 1000000
#define OBJECT_DECLARE_SIMPLE_TYPE(type, name) typedef struct type type;
#define g_autofree __attribute__((cleanup(free_buffer)))
#define g_autoptr(type) __attribute__((cleanup(free_byte_array))) type *
#define QEMU_CLOCK_VIRTUAL 0
#define MEMTXATTRS_UNSPECIFIED 0

typedef uint64_t hwaddr;
typedef unsigned guint;
typedef char SysBusDevice, MemoryRegion;
typedef bool *qemu_irq;
typedef int (*Dma)(int write, uint64_t addr, void *data, size_t length);

typedef struct {
    Dma access;
    bool failed;
} AddressSpace;

typedef struct {
    int64_t deadline;
    uint64_t revision;
} QEMUTimer;

typedef struct {
    uint8_t *data;
    guint len;
    size_t capacity;
} GByteArray;

static _Thread_local int64_t virtual_now;

static void *g_malloc0(size_t length)
{
    void *result = calloc(1, length);
    if (!result) {
        abort();
    }
    return result;
}

static void free_buffer(uint8_t **data)
{
    free(*data);
}

static GByteArray *g_byte_array_new(void)
{
    return g_malloc0(sizeof(GByteArray));
}

static void free_byte_array(GByteArray **array)
{
    free((*array)->data);
    free(*array);
}

static void g_byte_array_append(GByteArray *array, const uint8_t *data, guint length)
{
    size_t end = (size_t)array->len + length;
    if (end > array->capacity) {
        size_t capacity = array->capacity ? array->capacity * 2 : 64;
        array->capacity = capacity < end ? end : capacity;
        array->data = realloc(array->data, array->capacity);
        if (!array->data) {
            abort();
        }
    }
    memcpy(array->data + array->len, data, length);
    array->len = end;
}

static void qemu_set_irq(qemu_irq irq, bool level)
{
    *irq = level;
}

static void timer_mod(QEMUTimer *timer, int64_t deadline)
{
    timer->deadline = deadline;
    timer->revision++;
}

static void timer_del(QEMUTimer *timer)
{
    timer_mod(timer, -1);
}

static int64_t qemu_clock_get_ns(int clock)
{
    return virtual_now;
}

static int64_t expeed6_fe_frame_ns(AddressSpace *as, int64_t fallback)
{
    abort(); /* The host selects a fixed virtual clock, not the FE mode. */
}

static void stl_le_p(uint8_t *buf, uint32_t value)
{
    for (unsigned i = 0; i < 4; i++) {
        buf[i] = value >> (8 * i);
    }
}

static bool expeed6_dma_guard_ok(uint64_t addr, size_t length, const char *who)
{
    /* Preserve the upstream expeed6.c RTOS overlap predicate. The Python
     * callback separately validates every actual read and write before I/O. */
    return addr >= 0xc6100000u || addr + length <= 0xc1800000u;
}

static void address_space_read(AddressSpace *as, uint64_t addr, int attrs,
                               void *data, size_t length)
{
    if (!as->failed) {
        as->failed = !as->access(0, addr, data, length);
    }
}

static void address_space_write(AddressSpace *as, uint64_t addr, int attrs,
                                const void *data, size_t length)
{
    if (!as->failed) {
        as->failed = !as->access(1, addr, (void *)data, length);
    }
}

#include "h264-core.inc"

typedef struct {
    Expeed6H264State h264;
    AddressSpace as;
    QEMUTimer timer;
    int64_t now;
    bool irq;
    bool boundary_sync;
    bool boundary_pending;
    bool gate_command;
    bool command_seen;
} Probe;

Probe *probe_new(Dma dma, int64_t frame_ns, bool boundary_sync, bool gate_command)
{
    Probe *p = g_malloc0(sizeof(Probe));
    p->as.access = dma;
    p->h264.as = &p->as;
    p->h264.sync = &p->timer;
    p->h264.irq = &p->irq;
    p->h264.frame_ns = frame_ns;
    p->h264.encode = true;
    p->boundary_sync = boundary_sync;
    p->gate_command = gate_command;
    timer_del(&p->timer);
    return p;
}

void probe_free(Probe *p)
{
    free(p);
}

uint32_t probe_read(Probe *p, uint32_t offset, unsigned size)
{
    return expeed6_h264_read(&p->h264, offset, size);
}

void probe_write(Probe *p, uint32_t offset, uint32_t value, unsigned size)
{
    uint64_t revision = p->timer.revision;
    virtual_now = p->now;
    expeed6_h264_write(&p->h264, offset, value, size);
    if (offset == H264_CMD && value == 0x8000) {
        p->command_seen = true;
    }
    if (p->timer.revision != revision) {
        p->boundary_pending = false;
    }
    if (p->boundary_sync && offset == H264_ENABLE && value == 2 &&
        p->h264.reg[0x440 / 4] == 0x3000) {
        /* Model the sync boundary between driver commands. The stock
         * driver waits again here, including after each delivered AU.
         * During END keep the one-shot that upstream just cancelled. */
        timer_mod(&p->timer, p->now + SCALE_MS);
        p->boundary_pending = !p->h264.ending;
        p->command_seen = false;
    }
}

bool probe_fire(Probe *p)
{
    if (p->timer.deadline < 0 || p->as.failed) {
        return false;
    }
    virtual_now = p->now = p->timer.deadline;
    timer_del(&p->timer);
    bool encode = p->h264.encode;
    if (p->boundary_pending) {
        p->boundary_pending = false;
        p->h264.oneshot = true;
        p->h264.encode = false;
    }
    if (p->gate_command && !p->command_seen) {
        p->h264.encode = false;
    }
    expeed6_h264_sync(&p->h264);
    p->h264.encode = encode;
    return !p->as.failed;
}

#define GET_FIELD(type, name, field) \
    type probe_##name(const Probe *p) { return p->field; }
GET_FIELD(int64_t, deadline, timer.deadline)
GET_FIELD(int64_t, now, now)
GET_FIELD(bool, irq, irq)
GET_FIELD(bool, boundary_pending, boundary_pending)
GET_FIELD(bool, command_seen, command_seen)
GET_FIELD(uint32_t, status, h264.status)
GET_FIELD(uint32_t, frames, h264.frames)
GET_FIELD(uint32_t, bank_off, h264.bank_off)
GET_FIELD(uint32_t, bank_b, h264.bank_b)
GET_FIELD(uint32_t, ring_off, h264.ring_off)
GET_FIELD(uint32_t, ring_b, h264.ring_b)

void probe_inputs(const Probe *p, uint32_t *out)
{
    memcpy(out, p->h264.in_addr, sizeof(p->h264.in_addr));
}
