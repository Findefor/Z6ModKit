/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Host shim for qemu/expeed6_dsp.c, copyright (c) 2026 Arne Baeyens.
 * The loader extracts the core verbatim from the SHA-checked upstream
 * source at 663416a2eebf9ea67c6e4fd3bfe5e05606525975 (GPL-2.0-or-later).
 * No QEMU device registration, core-B program, or hardware is used here.
 */
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>

#define SCALE_US 1000
#define QEMU_CLOCK_VIRTUAL 0
#define OBJECT_DECLARE_SIMPLE_TYPE(type, name) typedef struct type type;

typedef uint64_t hwaddr;
typedef char SysBusDevice, MemoryRegion;
typedef struct {
    int level;
    jmp_buf *stop_after_raise;
} HostIrq, *qemu_irq;
typedef struct {
    int64_t deadline;
} QEMUTimer;

static _Thread_local int64_t virtual_now;

static void qemu_set_irq(qemu_irq irq, int level)
{
    irq->level = level;
    /* ACK-only test: end this callback directly after raising IRQ0,
     * before the unchanged core writes any reply state. */
    if (level && irq->stop_after_raise) {
        longjmp(*irq->stop_after_raise, 1);
    }
}

static void timer_mod(QEMUTimer *timer, int64_t deadline)
{
    timer->deadline = deadline;
}

static int64_t qemu_clock_get_ns(int clock)
{
    (void)clock;
    return virtual_now;
}

#include "dsp-core.inc"

typedef struct {
    Expeed6IpcuState core;
    HostIrq irqs[2];
    QEMUTimer timer;
    int64_t now;
} Probe;

Probe *probe_new(void)
{
    Probe *p = calloc(1, sizeof(*p));
    if (p) {
        p->timer.deadline = -1;
        p->core.job = &p->timer;
        p->core.irq[0] = &p->irqs[0];
        p->core.irq[1] = &p->irqs[1];
    }
    return p;
}

void probe_free(Probe *p)
{
    free(p);
}

uint32_t probe_read(Probe *p, uint32_t off)
{
    return ipcu_read(&p->core, off, 4);
}

void probe_write(Probe *p, uint32_t off, uint32_t val)
{
    virtual_now = p->now;
    ipcu_write(&p->core, off, val, 4);
}

int probe_irq(Probe *p)
{
    return p->irqs[0].level | (p->irqs[1].level << 1);
}

int64_t probe_now(Probe *p)
{
    return p->now;
}

int64_t probe_deadline(Probe *p)
{
    return p->timer.deadline;
}

void probe_advance(Probe *p, int64_t target)
{
    p->now = target;
}

void probe_fire(Probe *p, bool ack_only)
{
    p->now = p->timer.deadline;
    p->timer.deadline = -1;
    if (!ack_only) {
        ipcu_answer(&p->core);
        return;
    }

    jmp_buf stop;
    p->irqs[0].stop_after_raise = &stop;
    if (setjmp(stop) == 0) {
        ipcu_answer(&p->core);
    }
    p->irqs[0].stop_after_raise = NULL;
}
