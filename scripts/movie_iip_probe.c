/* Host bus and explicit model clock for the pinned one-shot and live IIP paths.
 * The upstream code is assembled locally from hash-checked files, not vendored. */
#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "iip_model.h"

typedef uint64_t hwaddr;
typedef int SysBusDevice, MemoryRegion, qemu_irq;
typedef struct { int64_t due; } QEMUTimer;
typedef MipuMem AddressSpace;
typedef struct Expeed6IipState Expeed6IipState;
enum { QEMU_CLOCK_VIRTUAL, MEMTXATTRS_UNSPECIFIED };

static int64_t now;
static int64_t qemu_clock_get_us(int clock) { return now; }
static bool timer_pending(QEMUTimer *t) { return t->due >= 0; }
static void timer_mod(QEMUTimer *t, int64_t due) { t->due = due; }
static void qemu_set_irq(qemu_irq irq, int level) { /* s->level is sampled by the host */ }

static void address_space_read(AddressSpace *as, hwaddr a, int attrs, void *b, size_t n)
{
    as->read(as->opaque, a, b, n);
}

static void address_space_write(AddressSpace *as, hwaddr a, int attrs, const void *b, size_t n)
{
    as->write(as->opaque, a, b, n);
}

/* No RTOS writes in this experiment; keep the actual range test. */
typedef int GHashTable;
#define g_hash_table_new(...) NULL
#define g_hash_table_contains(...) 1
#define g_hash_table_add(...) ((void)0)
#define warn_report(...) ((void)0)

static char why[256], path[128];
static int render_result;
/* One job can have several output units. A later path must not overwrite
 * the card unit's dry-run diagnostic, or stand in for its render result. */
static struct {
    char path[128], why[256];
    int result;
} outputs[IIP_UNIT_OUTS];

static void record_output(unsigned out, IipOutPath *p, int rc, IipEval *ev)
{
    unsigned k = out - IIP_UNIT_OUT0;
    assert(k < IIP_UNIT_OUTS);
    snprintf(outputs[k].path, sizeof(outputs[k].path), "%s", p->path);
    snprintf(outputs[k].why, sizeof(outputs[k].why), "%s", rc ? iip_eval_why(ev) : "");
    outputs[k].result = rc;
}

const char *probe_output_path(unsigned k) { assert(k < IIP_UNIT_OUTS); return outputs[k].path; }
const char *probe_output_why(unsigned k) { assert(k < IIP_UNIT_OUTS); return outputs[k].why; }
int probe_output_result(unsigned k) { assert(k < IIP_UNIT_OUTS); return outputs[k].result; }

static int observe_trace(IipEval *ev, unsigned out, IipOutPath *p)
{
    int rc = iip_out_trace(ev, out, p);
    if (outputs[out - IIP_UNIT_OUT0].result == -3)
        record_output(out, p, rc ? -2 : 1, ev);
    snprintf(path, sizeof(path), "%s", p->path);
    if (rc) snprintf(why, sizeof(why), "%s", iip_eval_why(ev));
    return rc;
}

static int observe_run(IipEval *ev, unsigned out, IipOutPath *p)
{
    render_result = iip_out_run(ev, out, p);
    record_output(out, p, render_result, ev);
    if (render_result) snprintf(why, sizeof(why), "%s", iip_eval_why(ev));
    return render_result;
}

#define iip_out_trace observe_trace
#define iip_out_run observe_run
/* The movie test supplies a memory window, not a sensor stream. The
 * second LV pass consults the real encoder's 64-entry snapshot. */
typedef struct { const uint8_t *y, *c; uint32_t w, h, gen; } Expeed6LvDevelop;
/* Optional device peer. Borrow the real develop pointers and generation;
 * don't copy them onto the requested W8 DRAM surface. */
typedef bool (*LvPeer)(Expeed6LvDevelop *);
static LvPeer peer;
void probe_peer(LvPeer fn) { peer = fn; }
static bool expeed6_mipu_lv_develop(Expeed6LvDevelop *d) { return peer && peer(d); }
static const uint32_t *encoder_inputs;
static bool expeed6_h264_is_input_plane(uint32_t addr)
{
    for (unsigned i = 0; addr && encoder_inputs && i < 64; i += 2)
        if (addr == encoder_inputs[i]) return true;
    return false;
}
#define qemu_clock_get_ns(clock) (now * 1000)
#define expeed6_fe_frame_ns(as, interval) (interval)
#include "movie_iip_upstream.inc"

static Expeed6IipState dev;
static QEMUTimer timer;
static AddressSpace bus;

void probe_init(void (*read)(void *, uint64_t, void *, size_t),
                void (*write)(void *, uint64_t, const void *, size_t))
{
    now = 0;
    peer = NULL;
    timer.due = -1;
    bus = (MipuMem){NULL, read, write};
    dev = (Expeed6IipState){.master = true, .job_timer = &timer, .pixels = true, .as = &bus};
}

/* Decoder-only checks use the same model parser and a private descriptor. */
int probe_phase_y(uint32_t addr, int32_t *y)
{
    IipScale scale;
    int rc = iip_scale_from_desc(&scale, addr, bus);
    if (!rc) *y = scale.phase[1];
    return rc;
}

void probe_write(unsigned off, uint32_t val, unsigned width)
{
    assert(off < IIP_SIZE && width == 4 && !(off & 3));
    iip_write(&dev, off, val, width);
}

unsigned probe_read(unsigned off) { return iip_read(&dev, off, 4); }
int probe_level(void) { return dev.level; }
int64_t probe_due(void) { return timer.due; }
const char *probe_path(void) { return path; }
const char *probe_why(void) { return why; }

void probe_live(const uint32_t *inputs)
{
    QEMUTimer next = {0};
    dev.lv_timer = &next;
    encoder_inputs = inputs;
    memset(outputs, 0, sizeof(outputs));
    for (unsigned k = 0; k < IIP_UNIT_OUTS; k++) outputs[k].result = -3;
    expeed6_iip_lv_frame(&dev);
    encoder_inputs = NULL;
    dev.lv_timer = NULL;
}

int probe_fire(void)
{
    assert(timer_pending(&timer));
    now = timer.due;
    timer.due = -1;
    *why = *path = 0;
    memset(outputs, 0, sizeof(outputs));
    for (unsigned k = 0; k < IIP_UNIT_OUTS; k++) outputs[k].result = -3;
    render_result = -2; /* armed does not mean rendered */
    expeed6_iip_job_done(&dev);
    return render_result;
}

/* The consumer of these IIP planes is the separate JPEG peripheral. */
#include "jpeg_model.h"
typedef struct Expeed6JpegState Expeed6JpegState;
#define qemu_log_mask(...) ((void)0)
static int jpeg_level;
#define qemu_set_irq(irq, level) (jpeg_level = (level))
/* No decode commands in a movie view submission. */
#define jpegco_decode(s) abort()
static size_t encoded_bytes;
static uint8_t *observe_encode(const JpegJob *job, MipuMem mem, size_t *len, const char **err)
{
    uint8_t *p = jpeg_model_encode(job, mem, len, err);
    encoded_bytes = *len;
    return p;
}
size_t jpeg_encoded_bytes(void) { return encoded_bytes; }
#define jpeg_model_encode observe_encode
#include "movie_jpeg_upstream.inc"

static Expeed6JpegState jpeg;
static QEMUTimer jpeg_timer;

void jpeg_init(void)
{
    jpeg_timer.due = -1;
    jpeg = (Expeed6JpegState){.as = &bus, .done = &jpeg_timer};
    jpeg_level = 0;
}

void jpeg_write(unsigned off, uint32_t value)
{
    assert(off < sizeof(jpeg.reg) && !(off & 3));
    jpegco_write(&jpeg, off, value, 4);
}

unsigned jpeg_read(unsigned off)
{
    assert(off < sizeof(jpeg.reg) && !(off & 3));
    return jpegco_read(&jpeg, off, 4);
}

int64_t jpeg_due(void) { return jpeg_timer.due; }
int jpeg_irq_level(void) { return jpeg_level; }

void jpeg_fire(void)
{
    assert(timer_pending(&jpeg_timer));
    now = jpeg_timer.due;
    jpeg_timer.due = -1;
    jpegco_done(&jpeg);
}
