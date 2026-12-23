/* Diagnostic memory lanes only. No path to guest memory or a file-backed image. */
#include "iip_model.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { LW = 2014, LH = 1130, LP = 3024, LY = 1920*1080, LC = LY/2,
       LRAW = 3040*1138, LDESCS = 512*1024 };
typedef struct {
    uint32_t regs[IIP_REGS_SIZE/4], slots[IIP_WIN_EN_INST];
    uint8_t units[IIP_UNIT_IDS];
    uint32_t out3, out1, used, commands;
    uint8_t desc[LDESCS];
} LiveRoute;
typedef struct {
    const uint8_t *raw;
    uint8_t middle[LW*LH*3/2], frame[LY+LC];
    unsigned nr, ny, nc, pos, pixels, dy, dc;
    MipuJob job;
    const LiveRoute *route;
    IipOutPath dst;
} LiveBuffers;

static void live_check(int good, int line)
{
    if (!good) {
        fprintf(stderr, "LIVE rejected transfer %d\n", line);
        exit(1);
    }
}
#define LOK(v) live_check(!!(v), __LINE__)

static void live_raw(void *ctx, uint64_t a, void *b, size_t n)
{
    LiveBuffers *x = ctx;
    unsigned off = (x->job.y0 + x->nr++) * 3040;
    LOK(n == 3040 && a == x->job.in_addr + off && off + n <= LRAW);
    memcpy(b, x->raw + off, n);
}

static void live_store(void *ctx, uint64_t a, const void *b, size_t n)
{
    LiveBuffers *x = ctx;
    LOK(n == LW);
    if (a >= x->job.c_addr) {
        LOK(x->nc < LH/2 && a == x->job.c_addr + x->nc*LW);
        memcpy(x->middle + LW*LH + LW*x->nc++, b, n);
    } else {
        LOK(x->ny < LH && a == x->job.y_addr + x->ny*LW);
        memcpy(x->middle + LW*x->ny++, b, n);
    }
}

static void live_develop(LiveBuffers *x, const uint32_t *regs, const uint8_t *raw)
{
    memset(x, 0, sizeof(*x));
    x->raw = raw;
    MipuJob *j = &x->job;
    mipu_job_from_regs(j, regs);
    LOK(j->in_bits == 12 && j->in_pitch == 3040 && j->x0 == 4 && j->y0 == 4);
    LOK(j->w == LW && j->h == LH && j->in_addr && j->out_pitch == LP);
    j->out_stream = 0;
    j->y_addr = 0x1000000000ull;
    j->c_addr = 0x2000000000ull;
    j->out_pitch = LW;
    LOK(!mipu_model_develop(j, (MipuMem){ x, live_raw, live_store }));
    LOK(x->nr == LH && x->ny == LH && x->nc == LH/2);
    x->raw = NULL;
}

static void live_read(void *ctx, uint64_t a, void *b, size_t n)
{
    LiveBuffers *x = ctx;
    const LiveRoute *q = x->route;
    uint64_t off = a - q->slots[8];
    if (off < LP*LH*3/2) {
        LOK(n && off % LP + n <= LW);
        memcpy(b, x->middle + off / LP * LW + off % LP, n);
        x->pixels += n;
    } else {
        uint32_t tag[2];
        LOK(x->pos + sizeof(tag) + n <= q->used);
        memcpy(tag, q->desc + x->pos, sizeof(tag));
        x->pos += sizeof(tag);
        LOK(tag[0] == a && tag[1] == n && n <= 1024);
        memcpy(b, q->desc + x->pos, n);
        x->pos += n;
    }
}

static void live_output(void *ctx, uint64_t a, const void *b, size_t n)
{
    LiveBuffers *x = ctx;
    if (x->dst.win == 3) {
        return; /* Render the shared node but not its display destination. */
    }
    LOK(x->dst.win == 1 && n == 1920);
    if (a == x->dst.dst.y + x->dy && x->dy < LY) {
        memcpy(x->frame + x->dy, b, n);
        x->dy += n;
    } else {
        LOK(a == x->dst.dst.c + x->dc && x->dc < LC);
        memcpy(x->frame + LY + x->dc, b, n);
        x->dc += n;
    }
}

static void live_scale(LiveBuffers *x, const LiveRoute *q)
{
    LOK(q->used <= LDESCS && q->commands == 164696 && q->out1 < IIP_UNIT_IDS && q->out3 < IIP_UNIT_IDS);
    x->route = q;
    IipEval *e = iip_eval_new(q->regs, q->units, q->slots, (MipuMem){x, live_read, live_output});
    LOK(!iip_out_run(e, q->out3, &x->dst) && x->dst.win == 3);
    LOK(!iip_out_run(e, q->out1, &x->dst) && x->dst.win == 1);
    iip_eval_free(e);
    LOK(x->pos == q->used && x->pixels == 5343106 && x->dy == LY && x->dc == LC);
}
