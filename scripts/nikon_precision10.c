/* Standalone 10-bit diagnostic. The generator inserts precision10_tap into
 * the pinned MIPU source before the original byte stores. No guest access. */
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "the register snapshot is little-endian"
#endif

enum {
    IN_W = 2014, IN_H = 1130, RAW_PITCH = 3040, RAW_ROWS = 1138,
    OUT_W = 1920, OUT_H = 1080,
    IN_Y = IN_W * IN_H, IN_C = IN_Y / 4,
    OUT_Y = OUT_W * OUT_H, OUT_C = OUT_Y / 4,
};
#define Y_ADDRESS UINT64_C(0x1000000000)
#define C_ADDRESS UINT64_C(0x2000000000)

typedef struct {
    MipuJob job;
    const uint8_t *raw;
    uint8_t *reference8;
    uint16_t *middle;
    unsigned reads, y_rows, c_rows, quads;
    int fault;
} Precision10;

static uint16_t code10(float n)
{
    const float top = 1023.0f;
    return n <= 0.0f ? 0 : n >= top ? (uint16_t)top : (uint16_t)(n + 0.5f);
}

static void precision10_tap(void *opaque, uint32_t qx, uint32_t qy,
                            float y, float cb, float cr)
{
    Precision10 *p = opaque;
    const unsigned qw = IN_W / 2;
    if (qx >= qw || qy >= IN_H / 2 || p->quads++ != qy * qw + qx ||
            !isfinite(y) || !isfinite(cb) || !isfinite(cr)) {
        p->fault = 1;
        return;
    }
    const uint16_t luma = code10(1023.0f * y);
    uint16_t *ys = p->middle + 2 * qy * IN_W + 2 * qx;
    ys[0] = ys[1] = ys[IN_W] = ys[IN_W + 1] = luma;
    p->middle[IN_Y + qy * qw + qx] = code10(512.0f + 1023.0f * cb);
    p->middle[IN_Y + IN_C + qy * qw + qx] = code10(512.0f + 1023.0f * cr);
}

static void precision10_read(void *opaque, uint64_t address, void *dest, size_t count)
{
    Precision10 *p = opaque;
    const unsigned row = p->job.y0 + p->reads++;
    const size_t offset = (size_t)row * RAW_PITCH;
    if (count != RAW_PITCH || row >= RAW_ROWS || address != p->job.in_addr + offset) {
        p->fault = 1;
        memset(dest, 0, count);
        return;
    }
    memcpy(dest, p->raw + offset, count);
}

static void precision10_write(void *opaque, uint64_t address, const void *src, size_t count)
{
    Precision10 *p = opaque;
    const int chroma = address >= C_ADDRESS;
    const unsigned row = chroma ? p->c_rows++ : p->y_rows++;
    const uint64_t base = chroma ? C_ADDRESS : Y_ADDRESS;
    if (count != IN_W || row >= (chroma ? IN_H / 2 : IN_H) || address != base + row * IN_W) {
        p->fault = 1;
        return;
    }
    if (p->reference8) {
        memcpy(p->reference8 + (chroma ? IN_Y : 0) + row * IN_W, src, count);
    }
}

/* The simple IIP box stage: x maps to floor(x * dw / sw), while the
 * vertical span begins at floor(dy * sh / dh). No byte quantization here. */
static void precision10_scale(const uint16_t *src, unsigned sw, unsigned sh,
                              uint8_t *dst, unsigned dw, unsigned dh)
{
    for (unsigned dy = 0; dy < dh; dy++) {
        const unsigned y0 = dy * sh / dh;
        const unsigned y1 = (dy + 1) * sh / dh;
        for (unsigned dx = 0; dx < dw; dx++) {
            const unsigned x0 = (dx * sw + dw - 1) / dw;
            const unsigned x1 = ((dx + 1) * sw + dw - 1) / dw;
            const unsigned count = (x1 - x0) * (y1 - y0);
            unsigned sum = 0;
            for (unsigned y = y0; y < y1; y++) {
                for (unsigned x = x0; x < x1; x++) {
                    sum += src[y * sw + x];
                }
            }
            const unsigned result = (sum + count / 2) / count;
            dst[0] = (uint8_t)result;
            dst[1] = (uint8_t)(result >> 8);
            dst += 2;
        }
    }
}

/* Fixed-size buffers: 0x6000 LE registers, 3040*1138 RAW12, and
 * 1920*1080*3 planar YUV420P10LE. The optional W8 reference is IN_Y*3/2
 * bytes of the original tight Y plus interleaved CbCr path. */
int nikon_develop10_observe(const void *regs, const void *raw, void *out, void *reference8)
{
    if (!regs || !raw || !out) {
        return EINVAL;
    }
    uint32_t snapshot[MIPU_MODEL_REGS / sizeof(uint32_t)];
    memcpy(snapshot, regs, sizeof snapshot);
    Precision10 p = { .raw = raw, .reference8 = reference8 };
    mipu_job_from_regs(&p.job, snapshot);
    MipuJob *job = &p.job;
    if (job->in_bits != 12 || job->in_pitch != RAW_PITCH || job->x0 != 4 || job->y0 != 4 ||
            job->w != IN_W || job->h != IN_H || !job->in_addr || job->out_pitch != 3024) {
        return EINVAL;
    }
    p.middle = malloc((IN_Y + 2 * IN_C) * sizeof(*p.middle));
    if (!p.middle) {
        return ENOMEM;
    }
    job->out_stream = 0;
    job->y_addr = Y_ADDRESS;
    job->c_addr = C_ADDRESS;
    job->out_pitch = IN_W;
    const int rc = mipu_model_develop(job, (MipuMem){&p, precision10_read, precision10_write});
    if (rc || p.fault || p.reads != IN_H || p.y_rows != IN_H || p.c_rows != IN_H / 2 || p.quads != IN_C) {
        free(p.middle);
        return EIO;
    }
    uint8_t *dst = out;
    precision10_scale(p.middle, IN_W, IN_H, dst, OUT_W, OUT_H);
    precision10_scale(p.middle + IN_Y, IN_W / 2, IN_H / 2, dst + 2 * OUT_Y, OUT_W / 2, OUT_H / 2);
    precision10_scale(p.middle + IN_Y + IN_C, IN_W / 2, IN_H / 2,
                      dst + 2 * (OUT_Y + OUT_C), OUT_W / 2, OUT_H / 2);
    free(p.middle);
    return 0;
}

int develop10_checked(const void *regs, const void *raw, void *out)
{
    return nikon_develop10_observe(regs, raw, out, NULL);
}

/* On failure errno is nonzero and the output buffer is not populated.
 * Callers with an existing error channel should use develop10_checked. */
void develop10(const void *regs, const void *raw, void *out)
{
    errno = develop10_checked(regs, raw, out);
}
