/* Host diagnostic only. Include after the pinned MIPU y2x_gain_blend.
 * The caller owns RAW generation, profile, buffer sizes and publication.
 */
#ifndef NIKON_ROUTE47_PRECISION_H
#define NIKON_ROUTE47_PRECISION_H

#include <stdbool.h>
#include <math.h>
#include <stdint.h>
#include <stddef.h>

static inline uint16_t route47_code(float value)
{
    return value <= 0 ? 0 : value >= 4095 ? 4095 : (uint16_t)(value + 0.5f);
}

static inline float route47_site(const MipuJob *j, unsigned site, float sample)
{
    return fmaxf((sample + j->rggb_in_offset[site]) *
                 (j->rggb_gain[site] / 256.0f) + j->rggb_out_offset[site], 0);
}

/* Preserve the two measured green sites instead of averaging the quad.
 * R and B are shared within the quad: not a full-resolution demosaic.
 * f0/f1 are the widened LOAD_ROW results, before any output quantization.
 */
static inline bool route47_pair(const MipuJob *j, const float *tone_lin,
                               const float mat[9], const float *f0, const float *f1,
                               uint32_t x, uint16_t y[4], uint16_t c[4])
{
    if (!j || !tone_lin || !mat || !f0 || !f1 || !y || !c || y == c ||
        j->in_bits != 12 || j->tone_src != MIPU_SRC_REGS ||
        j->matrix_src != MIPU_SRC_REGS || j->rggb_src != MIPU_SRC_REGS ||
        j->w < 2 || j->h < 2 || j->w > 16384 || j->h > 16384 ||
        (j->x0 | j->y0 | j->w | j->h | x) & 1 ||
        j->x0 > UINT32_MAX - j->w || x < j->x0 || x - j->x0 >= j->w ||
        !isfinite(f0[x]) || !isfinite(f0[x+1]) ||
        !isfinite(f1[x]) || !isfinite(f1[x+1])) {
        return false;
    }

    const float r = route47_site(j, 0, f0[x]);
    const float b = route47_site(j, 3, f1[x+1]);
    const float green[2] = {route47_site(j, 1, f0[x+1]), route47_site(j, 2, f1[x])};
    uint16_t luma[2], chroma[4];
    for (unsigned row = 0; row < 2; row++) {
        float rgb[3];
        for (unsigned k = 0; k < 3; k++) {
            const float v = mat[3*k] * r + mat[3*k+1] * green[row] +
                            mat[3*k+2] * b - j->tone_offset;
            if (!isfinite(v)) {
                return false;
            }
            const unsigned i = v <= 0 ? 0 : v >= MIPU_TONE_MAX ? MIPU_TONE_MAX : (unsigned)v;
            rgb[k] = tone_lin[k * (MIPU_TONE_MAX + 1) + i];
        }
        float ycc[3];
        for (unsigned k = 0; k < 3; k++) {
            ycc[k] = j->ycc[3*k] * rgb[0] + j->ycc[3*k+1] * rgb[1] + j->ycc[3*k+2] * rgb[2];
            if (!isfinite(ycc[k])) {
                return false;
            }
        }
        const float gain = y2x_gain_blend(j->y2c_gain, j->y2x_gain_weight, ycc[0]);
        const float l = 4095.0f * (ycc[0] * y2x_gain_blend(j->y2y_gain, j->y2x_gain_weight, ycc[0]));
        const float cb = 2048.0f + 4095.0f * (ycc[1] * gain);
        const float cr = 2048.0f + 4095.0f * (ycc[2] * gain);
        if (!isfinite(l) || !isfinite(cb) || !isfinite(cr)) {
            return false;
        }
        luma[row] = route47_code(l);
        chroma[2*row] = route47_code(cb);
        chroma[2*row+1] = route47_code(cr);
    }
    for (unsigned i = 0; i < 4; i++) {
        y[i] = luma[i/2];
        c[i] = chroma[i];
    }
    return true;
}

/* One tight LE12 row, either Y or interleaved CbCr. No filler, no padding.
 * The two buffers must be disjoint. Validate the entire row before writing.
 */
static inline bool route47_pack(uint8_t *dst, size_t len, const uint16_t *src, size_t count)
{
    if (!dst || !src || count < 2 || count > 16384 || count % 2 || len != count * 3 / 2) {
        return false;
    }
    for (size_t i = 0; i < count; i++) {
        if (src[i] > 4095) {
            return false;
        }
    }
    for (size_t i = 0; i < count; i += 2) {
        dst[0] = (uint8_t)src[i];
        dst[1] = (uint8_t)((src[i] >> 8) | (src[i+1] << 4));
        dst[2] = (uint8_t)(src[i+1] >> 4);
        dst += 3;
    }
    return true;
}
#endif
